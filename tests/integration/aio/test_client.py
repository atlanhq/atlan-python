import asyncio
import time
from dataclasses import dataclass
from typing import AsyncGenerator, List, Optional
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import Headers
from httpx_retries import Retry
from pydantic.v1 import StrictStr

from pyatlan import __version__ as VERSION
from pyatlan.client.aio.client import AsyncAtlanClient
from pyatlan.client.atlan import DEFAULT_RETRY
from pyatlan.client.common.audit import LOGGER as AUDIT_LOGGER
from pyatlan.client.common.search_log import LOGGER as SEARCH_LOG_LOGGER
from pyatlan.client.common.search_log import (
    AssetViews,
    SearchLogRequest,
    SearchLogViewResults,
)
from pyatlan.errors import AuthenticationError, InvalidRequestError, NotFoundError
from pyatlan.model.aio.audit import AsyncAuditSearchResults
from pyatlan.model.aio.search_log import AsyncSearchLogResults
from pyatlan.model.api_tokens import ApiToken
from pyatlan.model.assets import (
    Asset,
    AtlasGlossary,
    AtlasGlossaryCategory,
    AtlasGlossaryTerm,
    Connection,
    Database,
    DataContract,
    KnowledgeFile,
    Schema,
    Table,
)
from pyatlan.model.audit import AuditSearchRequest
from pyatlan.model.contract import DataContractSpec
from pyatlan.model.core import Announcement
from pyatlan.model.enums import (
    AnnouncementType,
    AtlanConnectorType,
    AtlanTypeCategory,
    DataContractStatus,
    EntityStatus,
    SortOrder,
    UTMTags,
)
from pyatlan.model.fluent_search import CompoundQuery, FluentSearch
from pyatlan.model.search import (
    DSL,
    Bool,
    IndexSearchRequest,
    IndexSearchRequestMetadata,
    SortItem,
    Term,
)
from pyatlan.model.user import UserMinimalResponse
from pyatlan.pkg.utils import get_client_async
from pyatlan.utils import get_python_version
from tests.integration.aio.utils import (
    async_search_with_retry,
    create_database_async,
    create_glossary_async,
    create_token_async,
    delete_asset_async,
    delete_token_async,
    remove_announcement_async,
    remove_certificate_async,
    update_announcement_async,
    update_certificate_async,
)
from tests.integration.client import TestId

CLASSIFICATION_NAME = "Issue"
CLASSIFICATION_NAME2 = "Confidential"
SL_SORT_BY_TIMESTAMP = SortItem(field="timestamp", order=SortOrder.ASCENDING)
SL_SORT_BY_GUID = SortItem(field="entityGuidsAll", order=SortOrder.ASCENDING)
SL_SORT_BY_QUALIFIED_NAME = SortItem(
    field="entityQFNamesAll", order=SortOrder.ASCENDING
)
AUDIT_SORT_BY_GUID = SortItem(field="entityId", order=SortOrder.ASCENDING)
AUDIT_SORT_BY_LATEST = SortItem("created", order=SortOrder.DESCENDING)
MODULE_NAME = TestId.make_unique("AsyncClient")
TEST_USER_DESCRIPTION = "Automated testing of the Python SDK. (USER)"
TEST_SYSTEM_DESCRIPTION = "Automated testing of the Python SDK. (SYSTEM)"
call_count = 0


@pytest_asyncio.fixture(scope="module")
async def current_user(client: AsyncAtlanClient) -> UserMinimalResponse:
    return await client.user.get_current()


@pytest_asyncio.fixture(scope="module")
async def token(token_client: AsyncAtlanClient) -> AsyncGenerator[ApiToken, None]:
    token = None
    try:
        token = await create_token_async(token_client, MODULE_NAME)
        yield token
    finally:
        await delete_token_async(token_client, token)


@pytest_asyncio.fixture(scope="module")
async def expired_token(
    token_client: AsyncAtlanClient,
) -> AsyncGenerator[ApiToken, None]:
    token = None
    try:
        token = await token_client.token.create(
            f"{MODULE_NAME}-expired", validity_seconds=1
        )
        time.sleep(5)
        yield token
    finally:
        await delete_token_async(token_client, token)


@pytest_asyncio.fixture(scope="module")
async def argo_fake_token(
    token_client: AsyncAtlanClient,
) -> AsyncGenerator[ApiToken, None]:
    token = None
    try:
        token = await token_client.token.create(f"{MODULE_NAME}-fake-argo")
        yield token
    finally:
        await delete_token_async(token_client, token)


@pytest_asyncio.fixture(scope="module")
async def glossary(
    client: AsyncAtlanClient,
) -> AsyncGenerator[AtlasGlossary, None]:
    g = AtlasGlossary.creator(name=StrictStr(MODULE_NAME))
    g.description = TEST_SYSTEM_DESCRIPTION
    g.user_description = TEST_USER_DESCRIPTION
    response = await client.asset.save(g)
    result = response.assets_created(AtlasGlossary)[0]
    assert result
    yield result
    await delete_asset_async(client, guid=g.guid, asset_type=AtlasGlossary)


@pytest_asyncio.fixture(scope="module")
async def term(
    client: AsyncAtlanClient, glossary: AtlasGlossary
) -> AsyncGenerator[AtlasGlossaryTerm, None]:
    t = AtlasGlossaryTerm.creator(
        name=StrictStr(MODULE_NAME),
        glossary_guid=StrictStr(glossary.guid),
    )
    t.description = f"{TEST_SYSTEM_DESCRIPTION} Term"
    t.user_description = f"{TEST_USER_DESCRIPTION} Term"
    response = await client.asset.save(t)
    result = response.assets_created(AtlasGlossaryTerm)[0]
    assert result
    yield result
    await delete_asset_async(client, guid=t.guid, asset_type=AtlasGlossaryTerm)


@pytest_asyncio.fixture(scope="module")
async def knowledge_file(
    client: AsyncAtlanClient,
) -> AsyncGenerator[KnowledgeFile, None]:
    # KnowledgeFile has no creator(); a bare save is enough for a link target.
    kf = KnowledgeFile(
        attributes=KnowledgeFile.Attributes(
            name=f"{MODULE_NAME}.md",
            qualified_name=f"default/knowledge/{MODULE_NAME}",
        )
    )
    response = await client.asset.save(kf)
    result = response.assets_created(KnowledgeFile)[0]
    assert result
    yield result
    await delete_asset_async(client, guid=result.guid, asset_type=KnowledgeFile)


@dataclass()
class AuditInfo:
    qualified_name: str = ""
    type_name: str = ""
    guid: str = ""


@pytest_asyncio.fixture(scope="module")
async def audit_info():
    return AuditInfo()


@pytest_asyncio.fixture(scope="module")
async def announcement():
    return Announcement(
        announcement_title="Important Announcement",
        announcement_message="Very important info",
        announcement_type=AnnouncementType.ISSUE,
    )


@pytest_asyncio.fixture(scope="module")
async def term1(
    client: AsyncAtlanClient, glossary: AtlasGlossary
) -> AsyncGenerator[AtlasGlossaryTerm, None]:
    t = AtlasGlossaryTerm.creator(
        name=StrictStr(f"{MODULE_NAME}-term1"),
        glossary_guid=StrictStr(glossary.guid),
    )
    response = await client.asset.save(t)
    result = response.assets_created(AtlasGlossaryTerm)[0]
    assert result
    yield result
    await delete_asset_async(client, guid=result.guid, asset_type=AtlasGlossaryTerm)


@pytest_asyncio.fixture(scope="module")
async def term2(
    client: AsyncAtlanClient, glossary: AtlasGlossary
) -> AsyncGenerator[AtlasGlossaryTerm, None]:
    t = AtlasGlossaryTerm.creator(
        name=StrictStr(f"{MODULE_NAME}-term2"),
        glossary_guid=StrictStr(glossary.guid),
    )
    response = await client.asset.save(t)
    result = response.assets_created(AtlasGlossaryTerm)[0]
    assert result
    yield result
    await delete_asset_async(client, guid=result.guid, asset_type=AtlasGlossaryTerm)


@pytest_asyncio.fixture(scope="module")
async def category1(
    client: AsyncAtlanClient, glossary: AtlasGlossary
) -> AsyncGenerator[AtlasGlossaryCategory, None]:
    c = AtlasGlossaryCategory.creator(
        name=StrictStr(f"{MODULE_NAME}-category1"),
        glossary_guid=StrictStr(glossary.guid),
    )
    response = await client.asset.save(c)
    result = response.assets_created(AtlasGlossaryCategory)[0]
    assert result
    yield result
    await delete_asset_async(client, guid=result.guid, asset_type=AtlasGlossaryCategory)


@pytest_asyncio.fixture(scope="module")
async def database(client: AsyncAtlanClient) -> AsyncGenerator[Database, None]:
    database_obj = await create_database_async(client, MODULE_NAME)
    assert database_obj
    yield database_obj
    await delete_asset_async(client, guid=database_obj.guid, asset_type=Database)


@pytest_asyncio.fixture(scope="module")
async def schema_with_db_qn(
    client: AsyncAtlanClient, database: Database
) -> AsyncGenerator[Schema, None]:
    assert database.qualified_name is not None
    s = Schema.creator(
        name=f"{MODULE_NAME}-schema", database_qualified_name=database.qualified_name
    )
    s.qualified_name = database.qualified_name  # Same QN as database for testing
    response = await client.asset.save(s)
    result = response.assets_created(Schema)[0]
    assert result
    yield result
    await delete_asset_async(client, guid=result.guid, asset_type=Schema)


@pytest_asyncio.fixture(scope="module")
async def audit_glossary(
    client: AsyncAtlanClient,
) -> AsyncGenerator[AtlasGlossary, None]:
    created_glossary = await create_glossary_async(
        client, TestId.make_unique("test-audit-glossary")
    )
    yield created_glossary
    await delete_asset_async(
        client, guid=created_glossary.guid, asset_type=AtlasGlossary
    )


async def _audit_search_when_indexed(client, request, min_count, timeout=90):
    # Audit entries reach the search index asynchronously; poll until at
    # least min_count of them are visible (or the timeout passes, in which
    # case the caller's assertion reports what was found).
    deadline = time.time() + timeout
    while True:
        results = await client.audit.search(criteria=request, bulk=False)
        if results.total_count >= min_count or time.time() > deadline:
            return results
        await asyncio.sleep(5)


@pytest_asyncio.fixture(scope="module")
async def generate_audit_entries(
    client: AsyncAtlanClient, audit_glossary: AtlasGlossary
):
    log_count = 5
    for i in range(log_count):
        updater = AtlasGlossary.updater(
            qualified_name=audit_glossary.qualified_name,
            name=audit_glossary.name,
        )
        updater.description = f"Updated description {i + 1}"
        await client.asset.save(updater)
        time.sleep(1)

    request = AuditSearchRequest.by_guid(guid=audit_glossary.guid, size=log_count)
    response = await _audit_search_when_indexed(client, request, log_count)
    assert response.total_count >= log_count, (
        f"audit search failed, expected at least {log_count} log_count but got {response.total_count}."
    )
    # Force a wait to allow search entries to be indexed
    time.sleep(10)


async def _view_test_glossary_by_search(
    client: AsyncAtlanClient, sl_glossary: AtlasGlossary
) -> None:
    time.sleep(2)
    index = (
        FluentSearch().where(Asset.GUID.eq(sl_glossary.guid, case_insensitive=True))
    ).to_request()
    index.request_metadata = IndexSearchRequestMetadata(
        utm_tags=[
            UTMTags.ACTION_ASSET_VIEWED,
            UTMTags.UI_PROFILE,
            UTMTags.UI_SIDEBAR,
            UTMTags.PROJECT_SDK_PYTHON,
        ],
        save_search_log=True,
    )
    response = await client.asset.search(index)
    assert response.count == 1
    assert response.current_page()[0].name == sl_glossary.name
    time.sleep(2)


@pytest_asyncio.fixture(scope="module")
async def generate_search_logs(client: AsyncAtlanClient, sl_glossary: AtlasGlossary):
    log_count = 5

    for _ in range(log_count):
        await _view_test_glossary_by_search(client, sl_glossary)
        time.sleep(1)

    request = SearchLogRequest.views_by_guid(guid=sl_glossary.guid, size=20)
    response = await client.search_log.search(request)
    assert response.count >= log_count, (
        f"Expected at least {log_count} logs, but got {response.count}."
    )
    # Force a wait to allow search entries to be indexed
    time.sleep(10)


async def _assert_search_log_results(
    results, expected_sorts, size, TOTAL_LOG_ENTRIES, bulk=False
):
    assert results.count > size
    assert len(results.current_page()) == size
    counter = 0
    async for log in results:
        assert log
        counter += 1
    assert counter == TOTAL_LOG_ENTRIES
    assert results
    assert results._bulk is bulk
    assert results._criteria.dsl.sort == expected_sorts


async def _assert_audit_search_results(
    results, expected_sorts, size, TOTAL_AUDIT_ENTRIES, bulk=False
):
    assert results.total_count > size
    assert len(results.current_page()) == size
    counter = 0
    async for audit in results:
        assert audit
        counter += 1
    assert counter == TOTAL_AUDIT_ENTRIES
    assert results
    assert results._bulk is bulk
    assert results._criteria.dsl.sort == expected_sorts


@pytest_asyncio.fixture(scope="module")
async def sl_glossary(
    client: AsyncAtlanClient,
) -> AsyncGenerator[AtlasGlossary, None]:
    g = await create_glossary_async(
        client, TestId.make_unique(f"{MODULE_NAME}-sl-glossary")
    )
    yield g
    await delete_asset_async(client, guid=g.guid, asset_type=AtlasGlossary)


async def test_append_terms_with_guid(
    client: AsyncAtlanClient,
    term1: AtlasGlossaryTerm,
    database: Database,
):
    time.sleep(5)
    assert (
        updated_database := await client.asset.append_terms(
            guid=database.guid, asset_type=Database, terms=[term1]
        )
    )
    # Retrieve the updated database to verify terms were appended
    retrieved_database = await client.asset.get_by_guid(
        guid=updated_database.guid, asset_type=Database, ignore_relationships=False
    )
    assert retrieved_database.assigned_terms
    assert len(retrieved_database.assigned_terms) == 1
    assert retrieved_database.assigned_terms[0].guid == term1.guid


async def test_append_terms_with_qualified_name(
    client: AsyncAtlanClient,
    term1: AtlasGlossaryTerm,
    database: Database,
):
    time.sleep(5)
    assert await client.asset.append_terms(
        qualified_name=database.qualified_name, asset_type=Database, terms=[term1]
    )
    # Retrieve the updated database to verify terms were appended
    retrieved_database = await client.asset.get_by_guid(
        guid=database.guid, asset_type=Database, ignore_relationships=False
    )
    assert retrieved_database.assigned_terms
    assert len(retrieved_database.assigned_terms) == 1
    assert retrieved_database.assigned_terms[0].guid == term1.guid


async def test_append_terms_using_ref_by_guid_for_term(
    client: AsyncAtlanClient,
    term1: AtlasGlossaryTerm,
    database: Database,
):
    time.sleep(5)
    assert await client.asset.append_terms(
        qualified_name=database.qualified_name,
        asset_type=Database,
        terms=[AtlasGlossaryTerm.ref_by_guid(guid=term1.guid)],
    )
    # Retrieve the updated database to verify terms were appended
    retrieved_database = await client.asset.get_by_guid(
        guid=database.guid, asset_type=Database, ignore_relationships=False
    )
    assert retrieved_database.assigned_terms
    assert len(retrieved_database.assigned_terms) == 1
    assert retrieved_database.assigned_terms[0].guid == term1.guid


async def test_append_terms_with_same_qn(
    client: AsyncAtlanClient,
    term1: AtlasGlossaryTerm,
    database: Database,
    schema_with_db_qn: Schema,
):
    time.sleep(5)
    assert schema_with_db_qn.qualified_name == database.qualified_name
    assert await client.asset.append_terms(
        qualified_name=database.qualified_name,
        asset_type=Database,
        terms=[AtlasGlossaryTerm.ref_by_guid(guid=term1.guid)],
    )
    assert await client.asset.append_terms(
        qualified_name=schema_with_db_qn.qualified_name,
        asset_type=Schema,
        terms=[AtlasGlossaryTerm.ref_by_guid(guid=term1.guid)],
    )


async def test_replace_a_term(
    client: AsyncAtlanClient,
    term1: AtlasGlossaryTerm,
    term2: AtlasGlossaryTerm,
    database: Database,
):
    time.sleep(5)
    assert await client.asset.append_terms(
        qualified_name=database.qualified_name,
        asset_type=Database,
        terms=[AtlasGlossaryTerm.ref_by_guid(guid=term1.guid)],
    )

    assert await client.asset.replace_terms(
        guid=database.guid, asset_type=Database, terms=[term2]
    )

    retrieved_database = await client.asset.get_by_guid(
        guid=database.guid, asset_type=Database, ignore_relationships=False
    )
    assert retrieved_database.assigned_terms
    assert len(retrieved_database.assigned_terms) == 1
    assert retrieved_database.assigned_terms[0].guid == term2.guid


async def test_replace_terms_with_same_qn(
    client: AsyncAtlanClient,
    term2: AtlasGlossaryTerm,
    database: Database,
    schema_with_db_qn: Schema,
):
    time.sleep(5)
    assert schema_with_db_qn.qualified_name == database.qualified_name
    assert await client.asset.replace_terms(
        guid=database.guid, asset_type=Database, terms=[term2]
    )
    assert await client.asset.replace_terms(
        guid=schema_with_db_qn.guid, asset_type=Schema, terms=[term2]
    )


async def test_replace_all_term(
    client: AsyncAtlanClient,
    term1: AtlasGlossaryTerm,
    database: Database,
):
    time.sleep(5)
    assert await client.asset.append_terms(
        qualified_name=database.qualified_name,
        asset_type=Database,
        terms=[AtlasGlossaryTerm.ref_by_guid(guid=term1.guid)],
    )

    assert await client.asset.replace_terms(
        guid=database.guid, asset_type=Database, terms=[]
    )

    retrieved_database = await client.asset.get_by_guid(
        guid=database.guid, asset_type=Database, ignore_relationships=False
    )
    assert retrieved_database.assigned_terms == []
    assert len(retrieved_database.assigned_terms) == 0


async def test_remove_term(
    client: AsyncAtlanClient,
    term1: AtlasGlossaryTerm,
    term2: AtlasGlossaryTerm,
    database: Database,
):
    time.sleep(5)
    assert await client.asset.append_terms(
        qualified_name=database.qualified_name,
        asset_type=Database,
        terms=[
            AtlasGlossaryTerm.ref_by_guid(guid=term1.guid),
            AtlasGlossaryTerm.ref_by_guid(guid=term2.guid),
        ],
    )

    assert await client.asset.remove_terms(
        guid=database.guid,
        asset_type=Database,
        terms=[AtlasGlossaryTerm.ref_by_guid(term1.guid)],
    )

    retrieved_database = await client.asset.get_by_guid(
        guid=database.guid, asset_type=Database, ignore_relationships=False
    )
    assert retrieved_database.assigned_terms
    assert len(retrieved_database.assigned_terms) == 1
    assert retrieved_database.assigned_terms[0].guid == term2.guid


async def test_remove_terms_with_same_qn(
    client: AsyncAtlanClient,
    term1: AtlasGlossaryTerm,
    term2: AtlasGlossaryTerm,
    database: Database,
    schema_with_db_qn: Schema,
):
    time.sleep(5)
    assert schema_with_db_qn.qualified_name == database.qualified_name
    assert (
        updated_database := await client.asset.append_terms(
            qualified_name=database.qualified_name,
            asset_type=Database,
            terms=[
                AtlasGlossaryTerm.ref_by_guid(guid=term1.guid),
                AtlasGlossaryTerm.ref_by_guid(guid=term2.guid),
            ],
        )
    )
    assert await client.asset.remove_terms(
        guid=updated_database.guid,
        asset_type=Database,
        terms=[AtlasGlossaryTerm.ref_by_guid(term1.guid)],
    )
    assert (
        updated_schema := await client.asset.append_terms(
            qualified_name=schema_with_db_qn.qualified_name,
            asset_type=Schema,
            terms=[
                AtlasGlossaryTerm.ref_by_guid(guid=term1.guid),
                AtlasGlossaryTerm.ref_by_guid(guid=term2.guid),
            ],
        )
    )
    assert await client.asset.remove_terms(
        guid=updated_schema.guid,
        asset_type=Schema,
        terms=[AtlasGlossaryTerm.ref_by_guid(term1.guid)],
    )


@pytest_asyncio.fixture()
async def fresh_database(
    client: AsyncAtlanClient, connection: Connection
) -> AsyncGenerator[Database, None]:
    # Function-scoped like the sync module: each link test starts from an unlinked asset.
    db = Database.creator(
        name=TestId.make_unique("kf_db"),
        connection_qualified_name=connection.qualified_name,
    )
    response = await client.asset.save(db)
    result = response.assets_created(Database)[0]
    yield result
    await delete_asset_async(client, guid=result.guid, asset_type=Database)


def _active_linked_files(asset: Asset) -> List[KnowledgeFile]:
    # Atlas keeps an unlinked relationship with status DELETED; only ACTIVE ones count.
    return [
        f
        for f in (asset.knowledge_linked_files or [])
        if f.relationship_status != "DELETED"
    ]


async def test_append_knowledge_files_with_guid(
    client: AsyncAtlanClient,
    knowledge_file: KnowledgeFile,
    fresh_database: Database,
):
    time.sleep(5)
    assert (
        fresh_database := await client.asset.append_knowledge_files(
            guid=fresh_database.guid, asset_type=Database, files=[knowledge_file]
        )
    )
    fresh_database = await client.asset.get_by_guid(
        guid=fresh_database.guid, asset_type=Database, ignore_relationships=False
    )
    linked = _active_linked_files(fresh_database)
    assert len(linked) == 1
    assert linked[0].guid == knowledge_file.guid
    # Inverse end of the relationship is populated too.
    file = await client.asset.get_by_guid(
        guid=knowledge_file.guid, asset_type=KnowledgeFile, ignore_relationships=False
    )
    linked_assets = [
        a
        for a in (file.knowledge_linked_assets or [])
        if a.relationship_status != "DELETED"
    ]
    assert fresh_database.guid in {a.guid for a in linked_assets}


async def test_append_knowledge_files_with_qualified_name(
    client: AsyncAtlanClient,
    knowledge_file: KnowledgeFile,
    fresh_database: Database,
):
    time.sleep(5)
    assert (
        fresh_database := await client.asset.append_knowledge_files(
            qualified_name=fresh_database.qualified_name,
            asset_type=Database,
            files=[KnowledgeFile.ref_by_guid(guid=knowledge_file.guid)],
        )
    )
    fresh_database = await client.asset.get_by_guid(
        guid=fresh_database.guid, asset_type=Database, ignore_relationships=False
    )
    linked = _active_linked_files(fresh_database)
    assert len(linked) == 1
    assert linked[0].guid == knowledge_file.guid


async def test_replace_knowledge_files_with_empty_list_unlinks_all(
    client: AsyncAtlanClient,
    knowledge_file: KnowledgeFile,
    fresh_database: Database,
):
    time.sleep(5)
    assert await client.asset.append_knowledge_files(
        guid=fresh_database.guid, asset_type=Database, files=[knowledge_file]
    )
    assert (
        fresh_database := await client.asset.replace_knowledge_files(
            guid=fresh_database.guid, asset_type=Database, files=[]
        )
    )
    fresh_database = await client.asset.get_by_guid(
        guid=fresh_database.guid, asset_type=Database, ignore_relationships=False
    )
    assert not _active_linked_files(fresh_database)


async def test_remove_knowledge_files(
    client: AsyncAtlanClient,
    knowledge_file: KnowledgeFile,
    fresh_database: Database,
):
    time.sleep(5)
    assert await client.asset.append_knowledge_files(
        guid=fresh_database.guid, asset_type=Database, files=[knowledge_file]
    )
    assert (
        fresh_database := await client.asset.remove_knowledge_files(
            qualified_name=fresh_database.qualified_name,
            asset_type=Database,
            files=[KnowledgeFile.ref_by_guid(guid=knowledge_file.guid)],
        )
    )
    fresh_database = await client.asset.get_by_guid(
        guid=fresh_database.guid, asset_type=Database, ignore_relationships=False
    )
    assert not _active_linked_files(fresh_database)


async def test_typedef_get_headers(client: AsyncAtlanClient):
    headers = await client.typedef.get_headers()

    assert all(header.name and header.guid for header in headers)
    categories = {header.name: header.category for header in headers}
    assert categories["Table"] == AtlanTypeCategory.ENTITY
    assert AtlanTypeCategory.STRUCT in categories.values()


async def test_find_connections_by_name(client: AsyncAtlanClient):
    connections = await client.asset.find_connections_by_name(
        name="development",
        connector_type=AtlanConnectorType.SNOWFLAKE,
        attributes=["connectorName"],
    )
    assert len(connections) == 1
    assert connections[0].connector_name == AtlanConnectorType.SNOWFLAKE.value


async def test_get_asset_by_guid_good_guid(
    client: AsyncAtlanClient, glossary: AtlasGlossary
):
    glossary = await client.asset.get_by_guid(
        glossary.guid, AtlasGlossary, ignore_relationships=False
    )
    assert isinstance(glossary, AtlasGlossary)


async def test_get_asset_by_guid_without_asset_type(
    client: AsyncAtlanClient, glossary: AtlasGlossary
):
    glossary = await client.asset.get_by_guid(glossary.guid, ignore_relationships=False)
    assert isinstance(glossary, AtlasGlossary)


async def test_get_minimal_asset_without_asset_type(
    client: AsyncAtlanClient, glossary: AtlasGlossary
):
    glossary = await client.asset.retrieve_minimal(glossary.guid)
    assert isinstance(glossary, AtlasGlossary)


async def test_get_asset_by_guid_when_table_specified_and_glossary_returned_raises_not_found_error(
    client: AsyncAtlanClient, glossary: AtlasGlossary
):
    guid = glossary.guid
    with pytest.raises(
        NotFoundError,
        match=f"ATLAN-PYTHON-404-002 Asset with GUID {guid} is not of the type requested: Table.",
    ):
        await client.asset.get_by_guid(guid, Table, ignore_relationships=False)


async def test_get_by_guid_with_fs(client: AsyncAtlanClient, term: AtlasGlossaryTerm):
    time.sleep(5)
    # Default - should call `GET_ENTITY_BY_GUID` API
    result = await client.asset.get_by_guid(
        guid=term.guid, asset_type=AtlasGlossaryTerm
    )
    assert isinstance(result, AtlasGlossaryTerm)
    assert result.guid == term.guid
    assert hasattr(result, "attributes")
    assert result.attributes.name == term.name
    assert result.attributes.qualified_name == term.qualified_name
    assert result.description == f"{TEST_SYSTEM_DESCRIPTION} Term"
    assert result.user_description == f"{TEST_USER_DESCRIPTION} Term"
    # Ensure no relationship attributes are present
    assert result.anchor is None

    # Should call `GET_ENTITY_BY_GUID` API with `ignore_relationships=False`
    result = await client.asset.get_by_guid(
        guid=term.guid, asset_type=AtlasGlossaryTerm, ignore_relationships=False
    )
    assert isinstance(result, AtlasGlossaryTerm)
    assert result.guid == term.guid
    assert hasattr(result, "attributes")
    assert result.attributes.name == term.name
    assert result.attributes.qualified_name == term.qualified_name
    assert result.description == f"{TEST_SYSTEM_DESCRIPTION} Term"
    assert result.user_description == f"{TEST_USER_DESCRIPTION} Term"
    assert result.anchor
    # These are not returned by the `GET_ENTITY_BY_GUID` API
    assert result.anchor.description is None
    assert result.anchor.user_description is None


async def test_get_by_qualified_name_with_fs(
    client: AsyncAtlanClient, term: AtlasGlossaryTerm
):
    time.sleep(5)
    # Default - should call `GET_ENTITY_BY_GUID` API
    assert term and term.qualified_name
    result = await client.asset.get_by_qualified_name(
        qualified_name=term.qualified_name, asset_type=AtlasGlossaryTerm
    )
    assert isinstance(result, AtlasGlossaryTerm)
    assert result.guid == term.guid
    assert hasattr(result, "attributes")
    assert result.attributes.name == term.name
    assert result.attributes.qualified_name == term.qualified_name
    assert result.description == f"{TEST_SYSTEM_DESCRIPTION} Term"
    assert result.user_description == f"{TEST_USER_DESCRIPTION} Term"
    # Ensure no relationship attributes are present
    assert result.anchor is None


async def test_get_asset_by_guid_bad_with_non_existent_guid_raises_not_found_error(
    client: AsyncAtlanClient,
):
    with pytest.raises(
        NotFoundError,
        match="ATLAN-PYTHON-404-000 Server responded with a not found "
        "error ATLAS-404-00-005: Given instance guid 76d54dd6 is invalid/not found",
    ):
        await client.asset.get_by_guid(
            "76d54dd6", AtlasGlossary, ignore_relationships=False
        )


async def test_upsert_when_no_changes(
    client: AsyncAtlanClient, glossary: AtlasGlossary
):
    response = await client.asset.save(glossary)
    assert len(response.assets_created(AtlasGlossary)) == 0
    assert len(response.assets_updated(AtlasGlossary)) == 0


async def test_get_by_qualified_name(client: AsyncAtlanClient, glossary: AtlasGlossary):
    assert glossary.qualified_name is not None
    glossary = await client.asset.get_by_qualified_name(
        glossary.qualified_name, AtlasGlossary, ignore_relationships=False
    )
    assert isinstance(glossary, AtlasGlossary)


async def test_get_by_qualified_name_when_superclass_specified_raises_not_found_error(
    client: AsyncAtlanClient, glossary: AtlasGlossary
):
    assert glossary.qualified_name is not None
    qualified_name = glossary.qualified_name
    with pytest.raises(
        NotFoundError,
        match=f"ATLAN-PYTHON-404-014 The Asset asset could not be found by name: {qualified_name}.",
    ):
        await client.asset.get_by_qualified_name(
            qualified_name, Asset, ignore_relationships=False
        )


async def test_add_classification(client: AsyncAtlanClient, term1: AtlasGlossaryTerm):
    assert term1.qualified_name is not None
    await client.asset.add_atlan_tags(
        asset_type=AtlasGlossaryTerm,
        qualified_name=term1.qualified_name,
        atlan_tag_names=[CLASSIFICATION_NAME],
        propagate=True,
        remove_propagation_on_delete=True,
        restrict_lineage_propagation=False,
    )
    glossary_term = await client.asset.get_by_guid(
        guid=term1.guid, asset_type=AtlasGlossaryTerm, ignore_relationships=False
    )
    assert glossary_term.atlan_tags
    assert len(glossary_term.atlan_tags) == 1
    classification = glossary_term.atlan_tags[0]
    assert str(classification.type_name) == CLASSIFICATION_NAME


@pytest.mark.order(after="test_add_classification")
async def test_include_atlan_tag_names(
    client: AsyncAtlanClient, term1: AtlasGlossaryTerm
):
    assert term1 and term1.qualified_name

    query = Term.with_type_name(term1.type_name) + Term.with_name(term1.name)
    request = IndexSearchRequest(
        dsl=DSL(query=query), exclude_atlan_tags=True, include_atlan_tag_names=False
    )

    # Use retry utility to handle search index eventual consistency
    response = await async_search_with_retry(client, request, expected_count=1)

    # Ensure classification names are not present
    assert response
    assert response.current_page() and len(response.current_page()) == 1
    assert response.current_page()[0].guid == term1.guid
    assert response.current_page()[0].classification_names is None

    request = IndexSearchRequest(
        dsl=DSL(query=query), exclude_atlan_tags=True, include_atlan_tag_names=True
    )

    # Use retry utility for the second search as well
    response = await async_search_with_retry(client, request, expected_count=1)

    # Ensure classification names are present
    assert response
    assert response.current_page() and len(response.current_page()) == 1
    assert response.current_page()[0].guid == term1.guid
    classification_names = response.current_page()[0].classification_names
    assert classification_names and len(classification_names) == 1


async def test_update_classification(
    client: AsyncAtlanClient, term1: AtlasGlossaryTerm
):
    assert term1.qualified_name is not None
    await client.asset.update_atlan_tags(
        asset_type=AtlasGlossaryTerm,
        qualified_name=term1.qualified_name,
        atlan_tag_names=[CLASSIFICATION_NAME],
        propagate=False,
        remove_propagation_on_delete=False,
        restrict_lineage_propagation=True,
    )
    glossary_term = await client.asset.get_by_guid(
        guid=term1.guid, asset_type=AtlasGlossaryTerm, ignore_relationships=False
    )
    assert glossary_term.atlan_tags
    assert len(glossary_term.atlan_tags) == 1
    classification = glossary_term.atlan_tags[0]
    assert str(classification.type_name) == CLASSIFICATION_NAME
    assert classification.propagate is False
    assert classification.remove_propagations_on_entity_delete is False
    assert classification.restrict_propagation_through_lineage is True


async def test_remove_classification(
    client: AsyncAtlanClient, term1: AtlasGlossaryTerm
):
    assert term1.qualified_name is not None
    await client.asset.remove_atlan_tags(
        asset_type=AtlasGlossaryTerm,
        qualified_name=term1.qualified_name,
        atlan_tag_names=[CLASSIFICATION_NAME],
    )


async def test_multiple_add_classification(
    client: AsyncAtlanClient, term1: AtlasGlossaryTerm
):
    assert term1.qualified_name is not None
    await client.asset.add_atlan_tags(
        asset_type=AtlasGlossaryTerm,
        qualified_name=term1.qualified_name,
        atlan_tag_names=[CLASSIFICATION_NAME, CLASSIFICATION_NAME2],
        propagate=True,
        remove_propagation_on_delete=True,
        restrict_lineage_propagation=False,
    )


async def test_multiple_update_classification(
    client: AsyncAtlanClient, term1: AtlasGlossaryTerm
):
    assert term1.qualified_name is not None
    await client.asset.update_atlan_tags(
        asset_type=AtlasGlossaryTerm,
        qualified_name=term1.qualified_name,
        atlan_tag_names=[CLASSIFICATION_NAME, CLASSIFICATION_NAME2],
        propagate=False,
        remove_propagation_on_delete=False,
        restrict_lineage_propagation=True,
    )
    glossary_term = await client.asset.get_by_guid(
        guid=term1.guid, asset_type=AtlasGlossaryTerm, ignore_relationships=False
    )
    assert glossary_term.atlan_tags
    assert len(glossary_term.atlan_tags) == 2

    for classification in glossary_term.atlan_tags:
        assert classification.propagate is False
        assert classification.remove_propagations_on_entity_delete is False
        assert classification.restrict_propagation_through_lineage is True


async def test_multiple_remove_classification(
    client: AsyncAtlanClient, term1: AtlasGlossaryTerm
):
    assert term1.qualified_name is not None
    await client.asset.remove_atlan_tags(
        asset_type=AtlasGlossaryTerm,
        qualified_name=term1.qualified_name,
        atlan_tag_names=[CLASSIFICATION_NAME, CLASSIFICATION_NAME2],
    )


async def test_glossary_update_certificate(
    client: AsyncAtlanClient, glossary: AtlasGlossary
):
    await update_certificate_async(client, glossary, AtlasGlossary)


async def test_glossary_term_update_certificate(
    client: AsyncAtlanClient, term1: AtlasGlossaryTerm, glossary: AtlasGlossary
):
    await update_certificate_async(client, term1, AtlasGlossaryTerm, glossary.guid)


async def test_glossary_category_update_certificate(
    client: AsyncAtlanClient, category1: AtlasGlossaryCategory, glossary: AtlasGlossary
):
    await update_certificate_async(
        client, category1, AtlasGlossaryCategory, glossary.guid
    )


async def test_glossary_remove_certificate(
    client: AsyncAtlanClient, glossary: AtlasGlossary
):
    await remove_certificate_async(client, glossary, AtlasGlossary)


async def test_glossary_term_remove_certificate(
    client: AsyncAtlanClient, term1: AtlasGlossaryTerm, glossary: AtlasGlossary
):
    await remove_certificate_async(client, term1, AtlasGlossaryTerm, glossary.guid)


async def test_glossary_category_remove_certificate(
    client: AsyncAtlanClient, category1: AtlasGlossaryCategory, glossary: AtlasGlossary
):
    await remove_certificate_async(
        client, category1, AtlasGlossaryCategory, glossary.guid
    )


async def test_glossary_update_announcement(
    client: AsyncAtlanClient, glossary: AtlasGlossary, announcement: Announcement
):
    await update_announcement_async(client, glossary, AtlasGlossary, announcement)


async def test_asset_remove_certificate_by_setting_none(
    client: AsyncAtlanClient, glossary: AtlasGlossary
):
    # Setup certificate first
    await update_certificate_async(client, glossary, AtlasGlossary)

    # Remove by setting to None
    updater = AtlasGlossary.updater(
        qualified_name=glossary.qualified_name, name=glossary.name
    )
    updater.certificate_status = None
    updater.certificate_status_message = None
    await client.asset.save(updater)

    # Verify removal
    test_asset = await client.asset.get_by_guid(
        guid=glossary.guid, asset_type=AtlasGlossary, ignore_relationships=False
    )
    assert test_asset.certificate_status is None
    assert test_asset.certificate_status_message is None


async def test_glossary_term_update_announcement(
    client: AsyncAtlanClient,
    term1: AtlasGlossaryTerm,
    glossary: AtlasGlossary,
    announcement: Announcement,
):
    await update_announcement_async(
        client, term1, AtlasGlossaryTerm, announcement, glossary.guid
    )


async def test_glossary_category_update_announcement(
    client: AsyncAtlanClient,
    category1: AtlasGlossaryCategory,
    glossary: AtlasGlossary,
    announcement: Announcement,
):
    await update_announcement_async(
        client, category1, AtlasGlossaryCategory, announcement, glossary.guid
    )


async def test_glossary_remove_announcement(
    client: AsyncAtlanClient, glossary: AtlasGlossary
):
    await remove_announcement_async(client, glossary, AtlasGlossary)


async def test_glossary_term_remove_announcement(
    client: AsyncAtlanClient, term1: AtlasGlossaryTerm, glossary: AtlasGlossary
):
    await remove_announcement_async(client, term1, AtlasGlossaryTerm, glossary.guid)


async def test_glossary_category_remove_announcement(
    client: AsyncAtlanClient, category1: AtlasGlossaryCategory, glossary: AtlasGlossary
):
    await remove_announcement_async(
        client, category1, AtlasGlossaryCategory, glossary.guid
    )


async def test_audit_find_by_user(
    client: AsyncAtlanClient,
    current_user: UserMinimalResponse,
    audit_info: AuditInfo,
):
    size = 10
    assert current_user.username

    results = await client.audit.search(
        AuditSearchRequest.by_user(current_user.username, size=size, sort=[])
    )
    assert results.total_count > 0
    assert size == len(results.current_page())
    audit_entity = results.current_page()[0]
    assert audit_entity.entity_qualified_name
    assert audit_entity.entity_id
    assert audit_entity.type_name
    audit_info.qualified_name = audit_entity.entity_qualified_name
    audit_info.guid = audit_entity.entity_id
    audit_info.type_name = audit_entity.type_name

    # Fetch next page and make sure pagination works
    await results.next_page()
    audit_entity_next_page = results._entity_audits[0]
    assert audit_entity != audit_entity_next_page


@pytest.mark.order(after="test_audit_find_by_user")
@patch.object(AUDIT_LOGGER, "debug")
async def test_audit_search_pagination(
    mock_logger,
    audit_glossary: AtlasGlossary,
    generate_audit_entries,
    client: AsyncAtlanClient,
):
    size = 2

    # Test audit search by GUID with default offset-based pagination
    dsl = DSL(
        query=Bool(filter=[Term(field="entityId", value=audit_glossary.guid)]),
        sort=[],
        size=size,
    )
    request = AuditSearchRequest(dsl=dsl)
    results = await _audit_search_when_indexed(client, request, size + 1)
    TOTAL_AUDIT_ENTRIES = results.total_count
    expected_sorts = [SortItem(field="entityId", order=SortOrder.ASCENDING)]
    await _assert_audit_search_results(
        results, expected_sorts, size, TOTAL_AUDIT_ENTRIES, False
    )

    # Test audit search by guid with `bulk` option using timestamp-based pagination
    dsl = DSL(
        query=Bool(filter=[Term(field="entityId", value=audit_glossary.guid)]),
        sort=[],
        size=size,
    )
    request = AuditSearchRequest(dsl=dsl)
    results = await client.audit.search(criteria=request, bulk=True)
    expected_sorts = [
        SortItem("created", order=SortOrder.ASCENDING),
        SortItem(field="entityId", order=SortOrder.ASCENDING),
    ]
    await _assert_audit_search_results(
        results, expected_sorts, size, TOTAL_AUDIT_ENTRIES, True
    )
    assert mock_logger.call_count == 1
    assert "Audit bulk search option is enabled." in mock_logger.call_args_list[0][0][0]
    mock_logger.reset_mock()

    # When the number of results exceeds the predefined
    # threshold and bulk is true and no pre-defined sort.
    with patch.object(AsyncAuditSearchResults, "_MASS_EXTRACT_THRESHOLD", -1):
        dsl = DSL(
            query=Bool(filter=[Term(field="entityId", value=audit_glossary.guid)]),
            sort=[],
            size=size,
        )
        request = AuditSearchRequest(dsl=dsl)
        results = await client.audit.search(criteria=request, bulk=True)
        expected_sorts = [
            SortItem("created", order=SortOrder.ASCENDING),
            SortItem(field="entityId", order=SortOrder.ASCENDING),
        ]
        await _assert_audit_search_results(
            results, expected_sorts, size, TOTAL_AUDIT_ENTRIES, True
        )
        assert mock_logger.call_count < TOTAL_AUDIT_ENTRIES
        assert (
            "Audit bulk search option is enabled."
            in mock_logger.call_args_list[0][0][0]
        )
        mock_logger.reset_mock()

    # When the number of results exceeds the predefined threshold and bulk is `False` and no pre-defined sort.
    # Then SDK automatically switches to a `bulk` search option using timestamp-based pagination
    with patch.object(AsyncAuditSearchResults, "_MASS_EXTRACT_THRESHOLD", -1):
        dsl = DSL(
            query=Bool(filter=[Term(field="entityId", value=audit_glossary.guid)]),
            sort=[],
            size=size,
        )
        request = AuditSearchRequest(dsl=dsl)
        results = await client.audit.search(criteria=request, bulk=False)
        results.total_count
        expected_sorts = [
            SortItem("created", order=SortOrder.ASCENDING),
            SortItem(field="entityId", order=SortOrder.ASCENDING),
        ]
        await _assert_audit_search_results(
            results, expected_sorts, size, TOTAL_AUDIT_ENTRIES, False
        )
        assert mock_logger.call_count < TOTAL_AUDIT_ENTRIES
        assert (
            "Result size (%s) exceeds threshold (%s)."
            in mock_logger.call_args_list[0][0][0]
        )
        mock_logger.reset_mock()


@pytest.mark.order(after="test_audit_find_by_user")
async def test_audit_find_by_qualified_name(
    client: AsyncAtlanClient, audit_info: AuditInfo
):
    assert audit_info.qualified_name
    assert audit_info.type_name
    size = 10

    results = await client.audit.search(
        AuditSearchRequest.by_qualified_name(
            qualified_name=audit_info.qualified_name,
            type_name=audit_info.type_name,
            size=size,
        )
    )

    assert results.total_count > 0
    count = len(results.current_page())
    assert count > 0 and count <= size


@pytest.mark.order(after="test_audit_find_by_user")
async def test_audit_find_by_guid(client: AsyncAtlanClient, audit_info: AuditInfo):
    assert audit_info.guid
    size = 10

    results = await client.audit.search(
        AuditSearchRequest.by_guid(
            guid=audit_info.guid,
            size=size,
        )
    )

    assert results.total_count > 0
    count = len(results.current_page())
    assert count > 0 and count <= size


async def test_audit_search_default_sorting(
    client: AsyncAtlanClient, audit_info: AuditInfo
):
    # Test empty sorting
    dsl = DSL(
        query=Bool(filter=[Term(field="entityId", value=audit_info.guid)]),
        sort=[],
        size=10,
        from_=0,
    )
    request = AuditSearchRequest(dsl=dsl)
    response = await client.audit.search(criteria=request)
    assert response
    sort_options = response._criteria.dsl.sort
    assert len(sort_options) == 1
    assert sort_options[0].field == AUDIT_SORT_BY_GUID.field

    # Sort without GUID
    dsl = DSL(
        query=Bool(filter=[Term(field="entityId", value=audit_info.guid)]),
        sort=[AUDIT_SORT_BY_LATEST],
        size=10,
        from_=0,
    )
    request = AuditSearchRequest(dsl=dsl)
    response = await client.audit.search(criteria=request)
    assert response
    sort_options = response._criteria.dsl.sort
    assert len(sort_options) == 2
    assert sort_options[0].field == AUDIT_SORT_BY_LATEST.field
    assert sort_options[1].field == AUDIT_SORT_BY_GUID.field

    # Sort with only GUID
    dsl = DSL(
        query=Bool(filter=[Term(field="entityId", value=audit_info.guid)]),
        sort=[AUDIT_SORT_BY_GUID],
        size=10,
        from_=0,
    )
    request = AuditSearchRequest(dsl=dsl)
    response = await client.audit.search(criteria=request)
    assert response
    sort_options = response._criteria.dsl.sort
    assert len(sort_options) == 1
    assert sort_options[0].field == AUDIT_SORT_BY_GUID.field

    # Sort with GUID and others
    dsl = DSL(
        query=Bool(filter=[Term(field="entityId", value=audit_info.guid)]),
        sort=[AUDIT_SORT_BY_GUID, AUDIT_SORT_BY_LATEST],
        size=10,
        from_=0,
    )
    request = AuditSearchRequest(dsl=dsl)
    response = await client.audit.search(criteria=request)
    assert response
    sort_options = response._criteria.dsl.sort
    assert len(sort_options) == 2
    assert sort_options[0].field == AUDIT_SORT_BY_GUID.field
    assert sort_options[1].field == AUDIT_SORT_BY_LATEST.field


async def test_search_log_most_recent_viewers(
    client: AsyncAtlanClient,
    current_user: UserMinimalResponse,
    sl_glossary: AtlasGlossary,
):
    await _view_test_glossary_by_search(client, sl_glossary)
    request = SearchLogRequest.most_recent_viewers(guid=sl_glossary.guid)
    response = await client.search_log.search(request)
    if not isinstance(response, SearchLogViewResults):
        pytest.fail(f"Failed to retrieve most recent viewers of : {sl_glossary.name}")
    viewers = response.user_views
    assert response.asset_views is None
    if viewers is not None:
        assert len(viewers) == 1
        for viewer in viewers:
            assert viewer.username
            assert viewer.view_count
            assert viewer.most_recent_view

    # Test exclude users
    assert current_user.username
    request = SearchLogRequest.most_recent_viewers(
        guid=sl_glossary.guid, exclude_users=[current_user.username]
    )
    response = await client.search_log.search(request)
    if not isinstance(response, SearchLogViewResults):
        pytest.fail(f"Failed to retrieve most recent viewers of : {sl_glossary.name}")
    assert response.count == 0
    assert response.user_views is not None
    assert len(response.user_views) == 0
    assert response.asset_views is None


@pytest.mark.order(after="test_search_log_most_recent_viewers")
async def test_search_log_most_viewed_assets(
    client: AsyncAtlanClient,
    current_user: UserMinimalResponse,
    sl_glossary: AtlasGlossary,
):
    def _assert_most_viewed_assets(
        details: Optional[List[AssetViews]],
    ):
        if details is not None:
            assert len(details) > 0
            for detail in details:
                assert detail.guid
                assert detail.total_views
                assert detail.distinct_users

    request = SearchLogRequest.most_viewed_assets(max_assets=10)
    response = await client.search_log.search(request)
    if not isinstance(response, SearchLogViewResults):
        pytest.fail("Failed to retrieve most viewed assets")
    assert response.user_views is None
    _assert_most_viewed_assets(response.asset_views)

    request = SearchLogRequest.most_viewed_assets(max_assets=10, by_different_user=True)
    response = await client.search_log.search(request)
    if not isinstance(response, SearchLogViewResults):
        pytest.fail("Failed to retrieve most viewed assets (by_different_user)")
    assert response.user_views is None
    _assert_most_viewed_assets(response.asset_views)

    # Test exclude users
    prev_count = response.count
    assert prev_count
    assert current_user.username
    request = SearchLogRequest.most_viewed_assets(
        max_assets=10, exclude_users=[current_user.username]
    )
    response = await client.search_log.search(request)
    if not isinstance(response, SearchLogViewResults):
        pytest.fail("Failed to retrieve most viewed assets")
    assert response.count < prev_count
    assert response.user_views is None
    _assert_most_viewed_assets(response.asset_views)


@pytest.mark.order(after="test_search_log_most_viewed_assets")
async def test_search_log_views_by_guid(
    client: AsyncAtlanClient,
    current_user: UserMinimalResponse,
    sl_glossary: AtlasGlossary,
):
    request = SearchLogRequest.views_by_guid(guid=sl_glossary.guid, size=10)
    response = await client.search_log.search(request)
    if not isinstance(response, AsyncSearchLogResults):
        pytest.fail("Failed to retrieve asset detailed log entries")
    log_entries = response.current_page()
    assert len(log_entries) == 1
    assert "Atlan-PythonSDK" in log_entries[0].user_agent
    assert "service-account-apikey" in log_entries[0].user_name
    assert log_entries[0].entity_guids_all[0] == sl_glossary.guid
    assert log_entries[0].ip_address
    assert log_entries[0].host
    assert log_entries[0].utm_tags
    assert log_entries[0].entity_guids_allowed
    assert log_entries[0].entity_qf_names_all
    assert log_entries[0].entity_qf_names_allowed
    assert log_entries[0].entity_type_names_all
    assert log_entries[0].entity_type_names_allowed
    assert log_entries[0].has_result
    assert log_entries[0].results_count
    assert log_entries[0].response_time
    assert log_entries[0].created_at
    assert log_entries[0].timestamp
    assert log_entries[0].failed is False
    assert log_entries[0].request_dsl
    assert log_entries[0].request_dsl_text
    assert log_entries[0].request_attributes is None
    assert log_entries[0].request_relation_attributes is None

    # Test exclude users
    assert current_user.username
    request = SearchLogRequest.views_by_guid(
        guid=sl_glossary.guid, size=10, exclude_users=[current_user.username]
    )
    response = await client.search_log.search(request)
    if not isinstance(response, AsyncSearchLogResults):
        pytest.fail("Failed to retrieve asset detailed log entries")
    assert response.count == 0
    assert len(response.current_page()) == 0


@patch.object(SEARCH_LOG_LOGGER, "debug")
async def test_search_log_pagination(
    mock_logger,
    generate_search_logs,
    sl_glossary: AtlasGlossary,
    client: AsyncAtlanClient,
):
    size = 2
    # Test search logs by GUID with default offset-based pagination
    search_log_request = SearchLogRequest.views_by_guid(
        guid=sl_glossary.guid,
        size=size,
        exclude_users=[],
    )

    results = await client.search_log.search(criteria=search_log_request, bulk=False)
    TOTAL_LOG_ENTRIES = results.count

    expected_sorts = [
        SortItem(field="timestamp", order=SortOrder.ASCENDING),
        SortItem(field="entityGuidsAll", order=SortOrder.ASCENDING),
    ]
    await _assert_search_log_results(results, expected_sorts, size, TOTAL_LOG_ENTRIES)

    # Test search logs by GUID with `bulk` option using timestamp-based pagination
    search_log_request = SearchLogRequest.views_by_guid(
        guid=sl_glossary.guid,
        size=size,
        exclude_users=[],
    )
    results = await client.search_log.search(criteria=search_log_request, bulk=True)
    expected_sorts = [
        SortItem(field="createdAt", order=SortOrder.ASCENDING),
        SortItem(field="entityGuidsAll", order=SortOrder.ASCENDING),
    ]
    await _assert_search_log_results(
        results, expected_sorts, size, TOTAL_LOG_ENTRIES, True
    )
    assert mock_logger.call_count == 1
    assert (
        "Search log bulk search option is enabled."
        in mock_logger.call_args_list[0][0][0]
    )
    mock_logger.reset_mock()

    # When the number of results exceeds the predefined threshold and bulk=True
    with patch.object(AsyncSearchLogResults, "_MASS_EXTRACT_THRESHOLD", -1):
        search_log_request = SearchLogRequest.views_by_guid(
            guid=sl_glossary.guid,
            size=size,
            exclude_users=[],
        )
        results = await client.search_log.search(criteria=search_log_request, bulk=True)
        expected_sorts = [
            SortItem(field="createdAt", order=SortOrder.ASCENDING),
            SortItem(field="entityGuidsAll", order=SortOrder.ASCENDING),
        ]
        await _assert_search_log_results(
            results, expected_sorts, size, TOTAL_LOG_ENTRIES, True
        )
        assert mock_logger.call_count < TOTAL_LOG_ENTRIES
        assert (
            "Search log bulk search option is enabled."
            in mock_logger.call_args_list[0][0][0]
        )
        mock_logger.reset_mock()

    # When results exceed threshold and bulk=False, SDK auto-switches to bulk search
    with patch.object(AsyncSearchLogResults, "_MASS_EXTRACT_THRESHOLD", -1):
        search_log_request = SearchLogRequest.views_by_guid(
            guid=sl_glossary.guid,
            size=size,
            exclude_users=[],
        )
        results = await client.search_log.search(
            criteria=search_log_request, bulk=False
        )
        expected_sorts = [
            SortItem(field="createdAt", order=SortOrder.ASCENDING),
            SortItem(field="entityGuidsAll", order=SortOrder.ASCENDING),
        ]
        await _assert_search_log_results(
            results, expected_sorts, size, TOTAL_LOG_ENTRIES
        )
        assert mock_logger.call_count < TOTAL_LOG_ENTRIES
        assert (
            "Result size (%s) exceeds threshold (%s)."
            in mock_logger.call_args_list[0][0][0]
        )
        mock_logger.reset_mock()


async def test_search_log_default_sorting(
    client: AsyncAtlanClient, sl_glossary: AtlasGlossary
):
    # Empty sorting
    request = SearchLogRequest.views_by_guid(guid=sl_glossary.guid, size=10, sort=[])
    response = await client.search_log.search(request)
    if not isinstance(response, AsyncSearchLogResults):
        pytest.fail("Failed to retrieve asset detailed log entries")
    assert response
    sort_options = response._criteria.dsl.sort
    assert len(sort_options) == 2
    assert sort_options[0].field == SL_SORT_BY_TIMESTAMP.field
    assert sort_options[1].field == SL_SORT_BY_GUID.field

    # Sort without GUID
    request = SearchLogRequest.views_by_guid(
        guid=sl_glossary.guid,
        size=10,
        sort=[SL_SORT_BY_QUALIFIED_NAME],
    )
    response = await client.search_log.search(request)
    if not isinstance(response, AsyncSearchLogResults):
        pytest.fail("Failed to retrieve asset detailed log entries")
    assert response
    sort_options = response._criteria.dsl.sort
    assert len(sort_options) == 3
    assert sort_options[0].field == SL_SORT_BY_QUALIFIED_NAME.field
    assert sort_options[1].field == SL_SORT_BY_TIMESTAMP.field
    assert sort_options[2].field == SL_SORT_BY_GUID.field

    # Sort with only GUID
    request = SearchLogRequest.views_by_guid(
        guid=sl_glossary.guid,
        size=10,
        sort=[SL_SORT_BY_GUID],
    )
    response = await client.search_log.search(request)
    if not isinstance(response, AsyncSearchLogResults):
        pytest.fail("Failed to retrieve asset detailed log entries")
    assert response
    sort_options = response._criteria.dsl.sort
    assert len(sort_options) == 2
    assert sort_options[0].field == SL_SORT_BY_GUID.field
    assert sort_options[1].field == SL_SORT_BY_TIMESTAMP.field

    # Sort with GUID and others
    request = SearchLogRequest.views_by_guid(
        guid=sl_glossary.guid,
        size=10,
        sort=[SL_SORT_BY_GUID, SL_SORT_BY_QUALIFIED_NAME],
    )
    response = await client.search_log.search(request)
    if not isinstance(response, AsyncSearchLogResults):
        pytest.fail("Failed to retrieve asset detailed log entries")
    assert response
    sort_options = response._criteria.dsl.sort
    assert len(sort_options) == 3
    assert sort_options[0].field == SL_SORT_BY_GUID.field
    assert sort_options[1].field == SL_SORT_BY_QUALIFIED_NAME.field
    assert sort_options[2].field == SL_SORT_BY_TIMESTAMP.field


@pytest.mark.skip(reason="Test failing due backend unauthenticated error")
async def test_client_401_token_refresh(
    client: AsyncAtlanClient,
    expired_token: ApiToken,
    argo_fake_token: ApiToken,
    monkeypatch,
):
    # Use a smaller retry count to speed up test execution
    DEFAULT_RETRY.total = 1

    # Retrieve required client information before updating the client with invalid API tokens
    assert argo_fake_token and argo_fake_token.guid
    argo_client_secret = await client.impersonate.get_client_secret(
        client_guid=argo_fake_token.guid
    )

    # Retrieve the user ID associated with the expired token's username
    # Since user credentials for API tokens cannot be retrieved directly, use the existing username
    expired_token_user_id = await client.impersonate.get_user_id(
        username=expired_token.username
    )

    # Initialize the client with an expired/invalid token (results in 401 Unauthorized errors)
    assert (
        expired_token
        and expired_token.attributes
        and expired_token.attributes.access_token
    )
    client = AsyncAtlanClient(
        api_key=expired_token.attributes.access_token, retry=DEFAULT_RETRY
    )
    expired_api_token = expired_token.attributes.access_token

    # Case 1: No user_id (default)
    # Verify that the client raises an authentication error when no user ID is provided
    assert client._user_client is None
    with pytest.raises(
        AuthenticationError,
        match="Server responded with an authentication error 401",
    ):
        await (
            FluentSearch()
            .where(CompoundQuery.active_assets())
            .where(CompoundQuery.asset_type(AtlasGlossary))
            .page_size(100)
            .execute_async(client=client)
        )

    # Case 2: Invalid user_id
    # Test that providing an invalid user ID results in the same authentication error
    client._user_id = "invalid-user-id"
    with pytest.raises(
        InvalidRequestError,
        match="Missing privileged credentials to impersonate users",
    ):
        await (
            FluentSearch()
            .where(CompoundQuery.active_assets())
            .where(CompoundQuery.asset_type(AtlasGlossary))
            .page_size(100)
            .execute_async(client=client)
        )

    # Case 3: Valid user_id associated with the expired token
    # This should trigger a retry, refresh the token
    # and use the new bearer token for subsequent requests
    # Set up a fake Argo client ID and client secret for impersonation
    monkeypatch.setenv("CLIENT_ID", argo_fake_token.client_id)
    monkeypatch.setenv("CLIENT_SECRET", argo_client_secret)

    # Configure the client with the user ID
    # of the expired token to ensure token refresh is possible
    client._user_id = expired_token_user_id

    # Verify that the API key is updated after the retry and the request succeeds
    results = await (
        FluentSearch()
        .where(CompoundQuery.active_assets())
        .where(CompoundQuery.asset_type(AtlasGlossary))
        .page_size(100)
        .execute_async(client=client)
    )

    # Confirm the API key has been updated and results are returned
    assert client.api_key != expired_api_token
    assert results and results.count >= 1

    # Verify similar results with get_client_async()
    # Setting ATLAN_API_KEY to empty string to force impersonation
    monkeypatch.setenv("ATLAN_API_KEY", "")
    assert expired_token_user_id
    client = await get_client_async(impersonate_user_id=expired_token_user_id)
    results = await (
        FluentSearch()
        .where(CompoundQuery.active_assets())
        .where(CompoundQuery.asset_type(AtlasGlossary))
        .page_size(100)
        .execute_async(client=client)
    )

    # Confirm the API key has been updated and results are returned
    assert client.api_key != expired_api_token
    assert results and results.count >= 1

    # Verify package headers are set correctly
    expected_common_headers = Headers(
        {
            "User-Agent": f"Atlan-PythonSDK/{VERSION}",
            "Accept-Encoding": "gzip, deflate",
            "Accept": "*/*",
            "Connection": "keep-alive",
            "x-atlan-agent": "sdk",
            "x-atlan-agent-id": "python",
            "x-atlan-client-origin": "product_sdk",
            "x-atlan-python-version": get_python_version(),
            "x-atlan-client-type": "async",
        }
    )

    # Clear package environment variables to test default headers
    for var in [
        "X_ATLAN_AGENT",
        "X_ATLAN_AGENT_ID",
        "X_ATLAN_AGENT_PACKAGE_NAME",
        "X_ATLAN_AGENT_WORKFLOW_ID",
    ]:
        monkeypatch.delenv(var, raising=False)

    client = await get_client_async(
        impersonate_user_id=expired_token_user_id, set_pkg_headers=False
    )
    assert client._async_session is not None
    assert expected_common_headers == client._async_session.headers

    # Set package environment variables to test package headers
    monkeypatch.setenv("X_ATLAN_AGENT", "agent_value")
    monkeypatch.setenv("X_ATLAN_AGENT_ID", "agent_id_value")
    monkeypatch.setenv("X_ATLAN_AGENT_PACKAGE_NAME", "package_name_value")
    monkeypatch.setenv("X_ATLAN_AGENT_WORKFLOW_ID", "workflow_id_value")

    expected = Headers(
        {
            "User-Agent": f"Atlan-PythonSDK/{VERSION}",
            "Accept-Encoding": "gzip, deflate",
            "Accept": "*/*",
            "Connection": "keep-alive",
            "x-atlan-client-origin": "product_sdk",
            "x-atlan-python-version": get_python_version(),
            "x-atlan-client-type": "async",
            "x-atlan-agent": "agent_value",
            "x-atlan-agent-id": "agent_id_value",
            "x-atlan-agent-package-name": "package_name_value",
            "x-atlan-agent-workflow-id": "workflow_id_value",
        }
    )
    client = await get_client_async(
        impersonate_user_id=expired_token_user_id, set_pkg_headers=True
    )
    assert client._async_session is not None
    assert expected == client._async_session.headers


def _client_with_invalid_token(client: AsyncAtlanClient, monkeypatch, new_tokens):
    # Only the sign-in is stubbed: impersonation needs credentials that exist
    # inside a tenant. Every 401 in these tests comes from Atlan itself.
    invalid = AsyncAtlanClient(
        base_url=client.base_url, api_key="invalid", retry=Retry(total=1)
    )
    invalid._user_id = "user-id"
    sign_in = AsyncMock(side_effect=new_tokens)
    monkeypatch.setattr(invalid.impersonate, "user", sign_in)
    return invalid, sign_in


async def test_client_401_refreshes_token_once_when_401_persists(
    client: AsyncAtlanClient, monkeypatch
):
    invalid, sign_in = _client_with_invalid_token(
        client, monkeypatch, [client.api_key] * 3
    )

    # The new token is valid (typedefs answer 200), but roles keep answering 401
    async def reject_roles(request):
        if request.url.path.endswith("/roles"):
            request.headers["authorization"] = "Bearer invalid"

    invalid._async_session.event_hooks["request"].append(reject_roles)

    with pytest.raises(AuthenticationError):
        await invalid.role.get(limit=1)

    assert sign_in.call_count == 1


async def test_client_401_next_request_can_refresh_token_again(
    client: AsyncAtlanClient, monkeypatch
):
    invalid, sign_in = _client_with_invalid_token(
        client, monkeypatch, ["still-invalid", client.api_key]
    )

    with pytest.raises(AuthenticationError):
        await invalid.role.get(limit=1)
    assert sign_in.call_count == 1

    assert (await invalid.role.get(limit=1)).records
    assert sign_in.call_count == 2


async def test_client_init_from_token_guid(
    client: AsyncAtlanClient, token: ApiToken, argo_fake_token: ApiToken, monkeypatch
):
    # In real-world scenarios, these values come from environment variables
    # configured at the Argo template level. The SDK uses these values to
    # create a temporary client, which allows us to find the `client_id` and `client_secret`
    # for the provided API token GUID, later used to initialize a client with its actual access token (API key) <- AsyncAtlanClient.from_token_guid()
    assert argo_fake_token and argo_fake_token.guid
    argo_client_secret = await client.impersonate.get_client_secret(
        client_guid=argo_fake_token.guid
    )
    monkeypatch.setenv("CLIENT_ID", argo_fake_token.client_id)
    monkeypatch.setenv("CLIENT_SECRET", argo_client_secret)

    # Ensure it's a valid API token
    assert token and token.username and token.guid
    assert "service-account" in token.username
    token_client_from_env_vars = await AsyncAtlanClient.from_token_guid(guid=token.guid)
    token_client_custom = await AsyncAtlanClient.from_token_guid(
        guid=token.guid,
        client_id=argo_fake_token.client_id,
        client_secret=argo_client_secret,
    )

    # Should be able to perform all operations
    # with this client as long as it has the necessary permissions
    results = await (
        FluentSearch()
        .where(CompoundQuery.active_assets())
        .where(CompoundQuery.asset_type(AtlasGlossary))
        .page_size(100)
        .execute_async(client=token_client_from_env_vars)
    )
    assert results and results.count >= 1

    results = await (
        FluentSearch()
        .where(CompoundQuery.active_assets())
        .where(CompoundQuery.asset_type(AtlasGlossary))
        .page_size(100)
        .execute_async(client=token_client_custom)
    )
    assert results and results.count >= 1


async def test_process_assets_when_no_assets_found(client: AsyncAtlanClient):
    async def should_never_be_called(_: Asset):
        pytest.fail("Should not be called")

    search = (
        FluentSearch()
        .where(Term.with_state("ACTIVE"))
        .where(Asset.NAME.startswith("zXZ"))
    )

    processed_count = await client.asset.process_assets(
        search=search, func=should_never_be_called
    )
    assert processed_count == 0


async def test_process_assets_when_assets_found(client: AsyncAtlanClient):
    async def doit(asset: Asset):
        global call_count
        call_count += 1

    search = (
        FluentSearch()
        .where(Term.with_state("ACTIVE"))
        .where(Asset.TYPE_NAME.eq("Table"))
        .where(Asset.NAME.startswith("B"))
    )
    expected_count = (await client.asset.search(search.to_request())).count

    processed_count = await client.asset.process_assets(search=search, func=doit)
    assert processed_count == expected_count


# ---------------------------------------------------------------------------
# Async contract tests — client.contracts (generate_initial_spec, delete,
# delete_latest_version)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="module")
async def async_spec_contract(
    client: AsyncAtlanClient,
    table: Table,
    connection: Connection,
):
    """Contract created via DataContractSpec model using the async client."""
    assert table and table.qualified_name and table.type_name

    spec = DataContractSpec(
        kind="DataContract",
        template_version="0.0.2",
        status=DataContractStatus.DRAFT,
        type=table.type_name,
        dataset=table.name or table.qualified_name.split("/")[-1],
        data_source=connection.name,
        description="Automated testing of the Python SDK - async spec-based.",
    )
    contract = DataContract.creator(
        asset_qualified_name=table.qualified_name,
        contract_spec=spec,
    )
    response = await client.asset.save(contract)
    created = response.assets_created(asset_type=DataContract)
    updated = response.assets_updated(asset_type=DataContract)
    result = (created or updated)[0]
    yield result
    await delete_asset_async(client, guid=result.guid, asset_type=DataContract)


@pytest.mark.order(before="test_async_contract_from_spec")
async def test_async_generate_initial_spec(client: AsyncAtlanClient, table: Table):
    """client.contracts.generate_initial_spec() returns parseable YAML (async)."""
    assert table and table.qualified_name

    yaml_spec = await client.contracts.generate_initial_spec(table)

    assert yaml_spec, "Expected a non-empty YAML string from generate_initial_spec"
    spec = DataContractSpec.from_yaml(yaml_spec)
    assert spec.kind == "DataContract"
    assert spec.type
    assert spec.dataset


async def test_async_contract_from_spec(
    client: AsyncAtlanClient, table: Table, async_spec_contract: DataContract
):
    """Async: DataContract created from DataContractSpec has the right asset linkage."""
    assert async_spec_contract and async_spec_contract.guid
    assert async_spec_contract.qualified_name
    assert table.qualified_name
    assert async_spec_contract.qualified_name.startswith(table.qualified_name)
    assert "/contract" in async_spec_contract.qualified_name

    fetched = await client.asset.get_by_guid(
        async_spec_contract.guid, asset_type=DataContract, ignore_relationships=False
    )
    assert fetched
    assert fetched.data_contract_asset_guid == table.guid
    assert fetched.data_contract_spec or fetched.data_contract_json
    assert fetched.data_contract_version and fetched.data_contract_version >= 1

    # hasContract / dataContractLatest / dataContractLatestCertified
    table_state = await client.asset.get_by_guid(
        table.guid, asset_type=Table, ignore_relationships=False
    )
    assert table_state.has_contract is True
    assert table_state.data_contract_latest is not None
    assert table_state.data_contract_latest.guid == async_spec_contract.guid
    assert table_state.data_contract_latest_certified is None  # DRAFT not certified


@pytest_asyncio.fixture(scope="module")
async def async_multi_version_contract(
    client: AsyncAtlanClient,
    table: Table,
    connection: Connection,
):
    """V1 DRAFT → V1 VERIFIED → V2 DRAFT lifecycle (async)."""
    import asyncio

    assert table and table.qualified_name and table.type_name
    asset_qn = table.qualified_name
    dataset_name = table.name or asset_qn.split("/")[-1]

    table_with_rels = await client.asset.get_by_guid(
        table.guid, asset_type=Table, ignore_relationships=False
    )
    if table_with_rels.data_contract_latest:
        try:
            await client.contracts.delete(table_with_rels.data_contract_latest.guid)
            await asyncio.sleep(2)
        except Exception:
            pass

    async def _save_spec(status_str: str, description: str) -> DataContract:
        spec = DataContractSpec(
            kind="DataContract",
            template_version="0.0.2",
            status=status_str,
            type=table.type_name,
            dataset=dataset_name,
            data_source=connection.name,
            description=description,
        )
        contract = DataContract.creator(
            asset_qualified_name=asset_qn,
            contract_spec=spec,
        )
        response = await client.asset.save(contract)
        created = response.assets_created(asset_type=DataContract)
        updated = response.assets_updated(asset_type=DataContract)
        return (created or updated)[0]

    v1 = await _save_spec("draft", "E2E test - DRAFT v1")
    await asyncio.sleep(3)
    await _save_spec("VERIFIED", "E2E test - VERIFIED v1")
    await asyncio.sleep(2)
    v2 = await _save_spec("draft", "E2E test - DRAFT v2")

    yield {"v1_guid": v1.guid, "v2_guid": v2.guid}

    try:
        await client.contracts.delete(v2.guid)
    except Exception:
        pass


@pytest.mark.order(before="test_async_delete_all_contract_versions")
@pytest.mark.xfail(
    strict=False,
    reason=(
        "delete_latest_version triggers an Atlas NPE on dq-dev: "
        "getRelationshipEdgeLabel() is null for contract version-chain attributes "
        "not yet deployed in this environment. Remove xfail once backend is updated."
    ),
)
async def test_async_delete_latest_version_restores_previous(
    client: AsyncAtlanClient, table: Table, async_multi_version_contract: dict
):
    """Async: deleting latest DRAFT restores VERIFIED v1 as dataContractLatest."""
    v2_guid = async_multi_version_contract["v2_guid"]
    assert v2_guid

    response = await client.contracts.delete_latest_version(v2_guid)

    assert response
    deleted = response.assets_deleted(asset_type=DataContract)
    assert deleted and len(deleted) == 1
    assert deleted[0].guid == v2_guid
    assert deleted[0].status == EntityStatus.DELETED

    table_after = await client.asset.get_by_guid(
        table.guid, asset_type=Table, ignore_relationships=False
    )
    assert table_after.has_contract is True
    assert table_after.data_contract_latest is not None
    assert table_after.data_contract_latest.guid != v2_guid
    assert table_after.data_contract_latest_certified is not None
    assert table_after.data_contract_latest_certified.guid != v2_guid


@pytest.mark.order(before="test_async_contract_from_spec")
async def test_async_delete_all_contract_versions(
    client: AsyncAtlanClient, table: Table, connection: Connection
):
    """Async: client.contracts.delete() purges all versions and clears asset attrs."""
    assert table and table.qualified_name and table.type_name
    dataset_name = table.name or table.qualified_name.split("/")[-1]

    spec = DataContractSpec(
        kind="DataContract",
        template_version="0.0.2",
        status=DataContractStatus.DRAFT,
        type=table.type_name,
        dataset=dataset_name,
        data_source=connection.name,
        description="Automated testing - async delete-all scenario.",
    )
    contract = DataContract.creator(
        asset_qualified_name=table.qualified_name,
        contract_spec=spec,
    )
    response = await client.asset.save(contract)
    created = response.assets_created(asset_type=DataContract)
    updated = response.assets_updated(asset_type=DataContract)
    saved = (created or updated)[0]
    assert saved and saved.guid

    del_response = await client.contracts.delete(saved.guid)

    assert del_response
    deleted = del_response.assets_deleted(asset_type=DataContract)
    assert deleted and len(deleted) >= 1
    assert saved.guid in {a.guid for a in deleted}
    for asset in deleted:
        assert asset.status == EntityStatus.DELETED

    table_after = await client.asset.get_by_guid(
        table.guid, asset_type=Table, ignore_relationships=False
    )
    assert not table_after.has_contract
    assert table_after.data_contract_latest is None
    assert table_after.data_contract_latest_certified is None
