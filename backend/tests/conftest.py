import pytest
import asyncio
from uuid import uuid4
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from app.main import app
from app.database import Base, get_db
from app.core.security import hash_password, create_access_token
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember

TEST_DATABASE_URL = "postgresql+asyncpg://kb_user:changeme@localhost:5432/knowledge_base_test"


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
async def test_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(
            __import__("sqlalchemy").text("""
                CREATE OR REPLACE FUNCTION documents_search_vector_update() RETURNS trigger AS $$
                BEGIN
                    NEW.search_vector :=
                        setweight(to_tsvector('simple', COALESCE(NEW.title, '')), 'A') ||
                        setweight(to_tsvector('simple', COALESCE(NEW.content, '')), 'B');
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;
            """)
        )
        await conn.execute(
            __import__("sqlalchemy").text("""
                DROP TRIGGER IF EXISTS trg_documents_search_vector ON documents;
                CREATE TRIGGER trg_documents_search_vector
                    BEFORE INSERT OR UPDATE OF title, content ON documents
                    FOR EACH ROW
                    EXECUTE FUNCTION documents_search_vector_update();
            """)
        )
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def db_session(test_engine):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
async def test_user(db_session):
    user = User(
        id=uuid4(),
        username="testuser",
        email="test@example.com",
        hashed_password=hash_password("password123"),
        display_name="测试用户",
        is_active=True,
        is_superadmin=False,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
async def admin_user(db_session):
    user = User(
        id=uuid4(),
        username="admin",
        email="admin@example.com",
        hashed_password=hash_password("admin123"),
        display_name="管理员",
        is_active=True,
        is_superadmin=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
async def other_user(db_session):
    user = User(
        id=uuid4(),
        username="outsider",
        email="outsider@example.com",
        hashed_password=hash_password("password123"),
        display_name="外部用户",
        is_active=True,
        is_superadmin=False,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
async def viewer_user(db_session):
    user = User(
        id=uuid4(),
        username="viewer",
        email="viewer@example.com",
        hashed_password=hash_password("password123"),
        display_name="只读用户",
        is_active=True,
        is_superadmin=False,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
async def test_workspace(db_session, test_user):
    workspace = Workspace(id=uuid4(), name="测试工作空间", description="test", owner_id=test_user.id)
    db_session.add(workspace)
    await db_session.flush()
    member = WorkspaceMember(id=uuid4(), workspace_id=workspace.id, user_id=test_user.id, role="admin")
    db_session.add(member)
    await db_session.flush()
    return workspace


@pytest.fixture
async def workspace_with_viewer(db_session, test_workspace, viewer_user):
    member = WorkspaceMember(id=uuid4(), workspace_id=test_workspace.id, user_id=viewer_user.id, role="viewer")
    db_session.add(member)
    await db_session.flush()
    return test_workspace


@pytest.fixture
def auth_headers(test_user):
    token = create_access_token({"sub": str(test_user.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(admin_user):
    token = create_access_token({"sub": str(admin_user.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def other_headers(other_user):
    token = create_access_token({"sub": str(other_user.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def viewer_headers(viewer_user):
    token = create_access_token({"sub": str(viewer_user.id)})
    return {"Authorization": f"Bearer {token}"}
