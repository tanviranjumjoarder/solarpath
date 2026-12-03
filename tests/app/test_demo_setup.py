"""A repeated demo setup must preserve projects, evidence and user progress."""
from sqlalchemy import func, select

from solarpath.config import Settings
from solarpath.db import DocumentVersion, Project
from solarpath.demo import DEMO_PROJECTS, load
from solarpath.domain.users import create_user
from solarpath.web.app import create_app


def test_demo_setup_reuses_projects_and_preserves_changes(tmp_path):
    settings = Settings(data_dir=tmp_path, secret_key="test-only", run_worker=False)
    app = create_app(settings)
    with app.state.session_factory() as session:
        create_user(session, "coordinator1", "test-only-password", "coordinator")
        create_user(session, "reviewer1", "test-only-password", "reviewer")
        session.commit()
    first = load(settings)
    with app.state.session_factory() as session:
        count = session.scalar(select(func.count()).select_from(DocumentVersion))
        session.get(Project, first[0]).property_alias = "Keep my rehearsal progress"
        session.commit()
    assert load(settings) == first
    with app.state.session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Project)) == len(DEMO_PROJECTS)
        assert session.scalar(select(func.count()).select_from(DocumentVersion)) == count
        assert count > 0
        assert session.get(Project, first[0]).property_alias == "Keep my rehearsal progress"


def test_demo_users_share_the_demo_password_but_a_normal_seed_does_not(tmp_path):
    from solarpath.__main__ import DEMO, DEMO_PASSWORD, seed
    from solarpath.domain.users import authenticate

    normal = Settings(data_dir=tmp_path / "normal", secret_key="test-only", run_worker=False)
    seed(normal)
    with create_app(normal).state.session_factory() as session:
        assert authenticate(session, "reviewer1", DEMO_PASSWORD) is None

    demo = Settings(data_dir=tmp_path / "demo", secret_key="test-only", run_worker=False)
    seed(demo)  # an older demo folder with random passwords
    seed(demo, DEMO_PASSWORD)  # make demo-setup resets them to the shared demo password
    with create_app(demo).state.session_factory() as session:
        for name, role in DEMO.items():
            user = authenticate(session, name, DEMO_PASSWORD)
            assert user is not None and user.role == role
