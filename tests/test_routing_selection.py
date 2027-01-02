"""Specialist selections and path groups (IC-12, AC-33, AC-34, AC-39, AC-65)."""
import inspect
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from lib import routing_selection as rs  # noqa: E402
from lib.path_glob import matches_glob  # noqa: E402
from lib.routing_manifest import framework_routing_model  # noqa: E402

KNOWN = {"ui-reviewer", "security-auditor", "code-reviewer", "orchestrator"}
RULE = {"id": "ui", "paths": ["**/*.css"], "roles": ["ui-reviewer"]}


def _findings(*rules):
    return rs.selection_findings({"review": {"pick": "all", "rules": list(rules)}}, {},
                                 known_roles=KNOWN, source="framework", path="selections")


def test_valid_rule_has_no_finding():
    assert _findings(RULE) == []


@pytest.mark.parametrize("change,text", [
    ({"id": "UI"}, "id"),
    ({"paths": ["../x"]}, "paths"),
    ({"paths": ["**/*.css"] * 11}, "paths"),
    ({"paths": []}, "paths"),
    ({"path-groups": ["nope"]}, "path-groups"),
    ({"sizes": ["XS"]}, "sizes"),
    ({"complexity": ["C1"]}, "complexity"),             # only with pick: one
    ({"when": "x"}, "when"),
    ({"roles": []}, "roles"),
    ({"roles": ["nobody"]}, "nobody"),
    ({"roles": ["orchestrator"]}, "orchestrator"),
    ({"extra": 1}, "extra"),
])
def test_invalid_rule_fields_are_named(change, text):
    found = _findings({**RULE, **change})
    assert len(found) == 1 and text in found[0] and found[0].startswith("routing.")


def test_rule_without_condition_duplicates_and_too_many_are_rejected():
    assert "condition" in _findings({"id": "ui", "roles": ["ui-reviewer"]})[0]
    assert "duplicate" in _findings(RULE, RULE)[0]
    assert _findings(*({**RULE, "id": f"r{n}"} for n in range(21)))


SENSITIVE = """permissions.py authentication.py authorization.py sessions.py tokens.py passwords.py
oauth2.py authService.ts loginForm.tsx user_auth_service.py useAuth.ts encryption.py authenticate.ts
authz.py oauth2Client.ts permissionsService.ts secretsManager.ts apiKeys.ts api_keys.py migration.py
rbacService.ts aclMiddleware.ts user_credentials.py credential.py authentication/x.py jwt/x.py
tokens/x.css db/migrate/001_add.rb alembic/versions/ab12_add.py""".split()
DELIVERY = """Pipfile Pipfile.lock .npmrc bun.lockb .circleci/config.yml requirements/dev.txt
api.Dockerfile .agent-meta .gitmodules package-lock.json .github/workflows/ci.yml""".split()


def _in(group, path):
    patterns = framework_routing_model(ROOT).path_groups[group]
    return any(matches_glob(p, path, groups=True) for p in patterns)


@pytest.mark.parametrize("path", SENSITIVE)
def test_sensitive_paths(path):
    assert _in("sensitive", path) and _in("sensitive", f"src/deep/{path}")


@pytest.mark.parametrize("path", ["AuthorCard.tsx", "author.py", "tokenizer.py", "src/orders/service.py"])
def test_harmless_paths(path):
    assert not _in("sensitive", path)


@pytest.mark.parametrize("path", DELIVERY)
def test_delivery_paths_are_not_sensitive(path):
    assert _in("delivery", path) and not _in("sensitive", path)


PATTERN_CASES = {
    # sensitive
    "**/{auth,oauth,oauth2,authn,authz,authentication,authorization,login,session,sessions,security,crypto,cryptography,encryption}/**":
        ("src/auth/login.py", "src/author/login.py"),
    "**/{secret,secrets,password,passwords,token,tokens,jwt,permission,permissions,rbac,acl,api_keys,apiKeys}/**":
        ("app/jwt/token.py", "app/tokenizer/x.py"),
    "**/{auth,oauth,authentication,authorization,login,session,security,crypto,encryption,secrets,token}{_,-}*/**":
        ("src/auth_service/x.py", "src/auth/x.py"),
    "**/*{_,-}{auth,oauth,authentication,authorization,login,session,security,crypto,encryption,secrets,tokens}/**":
        ("src/user_auth/x.py", "src/auth/x.py"),
    "**/{auth,oauth,oauth2,authn,authz,authenticate,authenticator,authentication,authorize,authorization,login,session,sessions}{.,_,-}*":
        ("auth.py", "author.py"),
    "**/{security,crypto,cryptography,encrypt,encryption}{.,_,-}*":
        ("crypto.py", "securitycheck.py"),
    "**/{secret,secrets,password,passwords,token,tokens,jwt,permission,permissions,rbac,acl,api_key,api_keys,api-key,api-keys}{.,_,-}*":
        ("api_keys.py", "tokenizer.py"),
    "**/*{.,_,-}{auth,oauth,oauth2,authn,authz,authenticate,authenticator,authentication,authorize,authorization,login,session,sessions}{.,_,-}*":
        ("user_auth_service.py", "author.py"),
    "**/*{.,_,-}{security,crypto,cryptography,encrypt,encryption}{.,_,-}*":
        ("app_security.py", "security.py"),
    "**/*{.,_,-}{secret,secrets,password,passwords,token,tokens,jwt,permission,permissions,rbac,acl,api_key,api_keys,api-key,api-keys}{.,_,-}*":
        ("user_token_store.py", "tokenizer.py"),
    "**/{auth,oauth,oauth2,authn,authz,authenticate,authenticator,authentication,authorize,authorization,login,session,sessions}[A-Z.]*":
        ("authService.ts", "author.py"),
    "**/{security,crypto,cryptography,encrypt,encryption,secret,secrets,password,passwords,token,tokens,jwt,permission,permissions,rbac,acl,apiKey,apiKeys}[A-Z.]*":
        ("apiKeys.ts", "tokenizer.py"),
    "**/*{Auth,OAuth,OAuth2,Authn,Authz,Authenticate,Authenticator,Authentication,Authorize,Authorization,Login,Session,Sessions}[A-Z.]*":
        ("useAuth.ts", "author.py"),
    "**/*{Security,Crypto,Cryptography,Encrypt,Encryption,Secret,Secrets,Password,Passwords,Token,Tokens,Jwt,JWT,Permission,Permissions,Rbac,Acl,ApiKey,ApiKeys}[A-Z.]*":
        ("SecretsManager.ts", "tokenizer.py"),
    "**/{migrations,migrate}/**":
        ("db/migrate/001_add.rb", "docs/migrations.md"),
    "**/alembic/versions/**":
        ("alembic/versions/ab12_add.py", "db/versions/ab12_add.py"),
    "**/{migration,migrations,migrate}.*":
        ("migration.py", "docs/migration-guide.md"),
    "**/*{rls,policies}*.sql":
        ("db/x_rls_policy.sql", "db/policy.sql"),
    "**/.env*":
        (".env.local", "env.local"),
    "**/*.{pem,key,p12,pfx}":
        ("certs/server.key", "docs/keynote.md"),
    "**/*credential*.*":
        ("user_credentials.py", "credit.json"),
    "**/{tls,ssl,certs}/**":
        ("certs/ca.pem", "docs/ssl-guide.md"),
    # delivery
    "**/.github/{workflows,actions}/**":
        (".github/workflows/ci.yml", ".github/other/ci.yml"),
    "**/.gitlab-ci.yml":
        (".gitlab-ci.yml", ".gitlab-ci.yaml"),
    "**/.circleci/**":
        (".circleci/config.yml", "docs/.circleci.md"),
    "**/{Dockerfile,Containerfile,Jenkinsfile}*":
        ("Dockerfile", "dockerfile"),
    "**/*.{Dockerfile,dockerfile}":
        ("api.Dockerfile", "api.Dockerfile.txt"),
    "**/{docker-compose,compose}*.{yml,yaml}":
        ("docker-compose.yml", "my-compose.yml"),
    "**/{.gitmodules,.agent-meta}":
        (".gitmodules", ".agent-meta.txt"),
    "**/{package.json,package-lock.json,pnpm-lock.yaml,yarn.lock,.npmrc}":
        ("package-lock.json", "package.yaml"),
    "**/bun.lock*":
        ("bun.lockb", "docs/bun.md"),
    "**/{pyproject.toml,setup.py,requirements*.txt,poetry.lock,uv.lock}":
        ("pyproject.toml", "docs/requirements.md"),
    "**/requirements/*.txt":
        ("requirements/dev.txt", "requirements/dev.md"),
    "**/Pipfile*":
        ("Pipfile.lock", "pipfile.lock"),
    "**/{go.mod,go.sum,Cargo.toml,Cargo.lock,Gemfile,Gemfile.lock,composer.json,composer.lock,pom.xml}":
        ("Gemfile.lock", "Gemfile.backup"),
    "**/build.gradle*":
        ("build.gradle.kts", "src/builder.gradle"),
    # contract
    "**/*.schema.json":
        ("config/project.schema.json", "config/project.schema.yaml"),
    "**/{openapi,swagger}*.{yaml,yml,json}":
        ("openapi.yaml", "docs/openapi.md"),
    "**/*.{proto,graphql}":
        ("api/user.proto", "api/user.py"),
    "**/{contract,contracts}/**":
        ("contracts/api.md", "docs/contract.md"),
    "**/contract*.*":
        ("contract.json", "my-contract.json"),
}


def test_every_shipped_pattern_has_a_hit_and_a_miss():
    """AC-65: one table row per pattern; a new pattern without a row fails."""
    groups = framework_routing_model(ROOT).path_groups
    assert set(PATTERN_CASES) == {p for group in groups.values() for p in group}
    for pattern, (hit, miss) in PATTERN_CASES.items():
        assert matches_glob(pattern, hit, groups=True) and not matches_glob(pattern, miss, groups=True)


def test_old_reviewer_matrix_is_gone():
    assert not (ROOT / "config" / "routing" / "reviewers.yaml").exists()


def _model(*inactive):
    model = framework_routing_model(ROOT)
    return replace(model, targets=tuple(t for t in model.targets if t not in inactive))


@pytest.mark.parametrize("files,roles", [
    (["src/ui/Form.tsx"], ("frontend-reviewer", "ui-reviewer")),                       # row 1
    (["db/migrations/0042_add.sql"], ("security-auditor", "database-reviewer")),      # row 2
    (["app/services/billing.py"], ("backend-reviewer",)),                             # row 3
    (["docs/guide.md"], ()),                                                          # rows 4, 18
    (["src/auth/login.ts"], ("security-auditor",)),                                   # row 17
    (["package-lock.json", ".github/workflows/ci.yml"], ("security-auditor",)),       # row 21
    (["db/migrate/001_add.rb"], ("security-auditor", "database-reviewer")),           # migration
    (["alembic/versions/ab12_add.py"], ("security-auditor", "database-reviewer")),
    ([], ()),
])
def test_review_rows(files, roles):
    result = rs.select_specialists(_model(), "review", files=files)
    assert (result.roles, result.inactive, result.complexity) == (roles, (), None)
    assert set(result.reasons) == set(roles)


def test_inactive_specialists_are_reported_not_selected():                            # row 5
    result = rs.select_specialists(
        _model("frontend-reviewer", "ui-reviewer"), "review", files=["src/ui/Form.tsx"])
    assert (result.roles, result.inactive) == ((), ("frontend-reviewer", "ui-reviewer"))


def test_when_rules_stay_undecided_and_the_result_is_stable():
    model = _model()
    rules = [*model.selections["review"]["rules"],
             {"id": "money", "source": "framework", "when": "Zahlungsverkehr", "roles": ["ui-reviewer"]}]
    model = replace(model, selections={"review": {"pick": "all", "rules": rules}})
    files = ["src/auth/login.ts", "app/api/x.py"]
    first = rs.select_specialists(model, "review", files=files)
    assert first.undecided == ("money",) and first.roles == ("security-auditor", "backend-reviewer")
    assert first == rs.select_specialists(model, "review", files=list(files))
    assert "task" not in inspect.signature(rs.select_specialists).parameters


def test_unknown_selection_is_a_value_error():
    with pytest.raises(ValueError, match="nope"):
        rs.select_specialists(_model(), "nope", files=[])


def test_rendered_file_matches_the_rules():
    model = _model("database-reviewer")
    text = rs.render_selections(model, {})
    for rule in model.selections["review"]["rules"]:
        assert text.count(f"`{rule['id']}`") == 1
    assert "Hier nicht aktiv: database-reviewer" in text
    for phrase in ("MISSING_SPECIALISTS", "BLOCKED", "höchstens einmal", "vorläufig", "rework_from"):
        assert phrase in text
    assert len(rs.render_selections(_model(), {}).encode("utf-8")) < 6000


def test_rendered_file_resolves_reviews_dir():
    model = _model()
    default = rs.render_selections(model, {})
    assert "{{" not in default
    assert "`docs/reviews/`" in default
    custom = rs.render_selections(model, {}, reviews_dir="docs/audits/reviews")
    assert "{{" not in custom
    assert "`docs/audits/reviews/`" in custom


def test_review_request_without_paths():                                              # row 13
    # Without paths nothing is selected; the follow-up run is rule text for the orchestrator.
    assert rs.select_specialists(_model(), "review", files=[]).roles == ()
    assert "ohne Pfade" in rs.render_selections(_model(), {})
    # With named paths row 13 equals row 1.
    assert rs.select_specialists(_model(), "review", files=["src/ui/Form.tsx"]).roles == (
        "frontend-reviewer", "ui-reviewer")


# --- Stage 6b Task 3: pick: one evaluation (IC-12) ---------------------------

PYTHON = [f"src/core/m{n}.py" for n in range(15)]


@pytest.mark.parametrize("files,size,level,role,reason", [
    (["src/ui/Form.tsx"], "M", "C2", "frontend-component-engineer", "frontend"),            # rows 6, 12
    (["src/ui/Form.tsx", "app/api.py"], "M", "C2", "developer", "matrix:M/C2"),             # row 7
    (PYTHON[:12], "L", "C2", "senior-developer", "matrix:L/C2"),                            # rows 8, 9
    ([], "M", "C2", "developer", "matrix:M/C2"),                                            # row 11
    (["src/auth/login.ts"], "S", "C2", "senior-developer", "matrix:S/C4"),                  # row 15
    (PYTHON, "L", "C1", "developer", "matrix:L/C1"),                                        # row 16
    (["src/ui/LoginForm.tsx"], "S", "C2", "senior-developer", "matrix:S/C4"),               # row 19
    (["config/app.schema.json"], "S", "C1", "senior-developer", "matrix:S/C4"),             # row 20
    (["package.json", "package-lock.json"], "S", "C2", "junior-developer", "matrix:S/C2"),  # row 23
    (["src/import/reader.py"], "S", "C2", "junior-developer", "matrix:S/C2"),               # row 24
    (["src/import/reader.py"], "S", "C3", "senior-developer", "matrix:S/C3"),               # row 25
    ([".gitmodules"], "S", "C1", "junior-developer", "matrix:S/C1"),                        # AC-65
    ([], None, None, "developer", "matrix:M/C2"),                                           # AC-64
])
def test_implement_rows(files, size, level, role, reason):
    result = rs.select_specialists(_model(), "implement", files=files, size=size, complexity=level)
    assert (result.roles, dict(result.reasons)) == ((role,), {role: reason})


def test_large_rebuild_reports_the_open_refactoring_rule():                                  # row 9
    result = rs.select_specialists(_model(), "implement", files=PYTHON[:12], size="L", complexity="C2")
    assert result.undecided == ("refactoring",)
    for level in ("C1", "C3"):
        assert rs.select_specialists(
            _model(), "implement", files=PYTHON[:12], size="L", complexity=level).undecided == ()


def test_inactive_roles_follow_the_fallback():                                               # row 10
    model = _model("junior-developer")
    result = rs.select_specialists(model, "implement", files=[], size="S")
    assert (result.roles, result.inactive) == (("developer",), ("junior-developer",))
    nobody = _model("junior-developer", "developer", "senior-developer", "principal-developer")
    assert rs.select_specialists(nobody, "implement", files=[], size="XL").roles == ()
    no_ui = rs.select_specialists(_model("frontend-component-engineer"), "implement",
                                  files=["src/ui/Form.tsx"], size="M")
    assert (no_ui.roles, no_ui.inactive) == (("developer",), ("frontend-component-engineer",))


def _with_rule(rule):
    model = _model()
    entry = model.selections["implement"]
    return replace(model, selections={**model.selections, "implement": {
        **entry, "rules": [*entry["rules"], rule]}})


def test_rule_order_is_project_framework_skill_matrix():
    files = ["src/ui/Form.tsx"]
    skill = {"id": "skill:x:own", "source": "skill:x", "paths": ["src/**"], "roles": ["tester"]}
    project = {"id": "extension:x-own", "source": "extension", "paths": ["src/**"], "roles": ["tester"]}

    def role(rule, files, level):
        return rs.select_specialists(_with_rule(rule), "implement", files=files, size="M",
                                     complexity=level).roles[0]
    assert role(skill, files, "C2") == "frontend-component-engineer"
    assert role(skill, ["src/a.py"], "C1") == role(skill, ["src/a.py"], "C2") == "tester"
    assert role(skill, ["src/a.py"], "C3") == role(skill, ["src/a.py"], "C4") == "senior-developer"
    assert {role(project, files, level) for level in ("C1", "C2", "C3", "C4")} == {"tester"}


def test_unknown_class_is_a_value_error():
    with pytest.raises(ValueError, match="C9"):
        rs.select_specialists(_model(), "implement", files=[], complexity="C9")


def test_review_ignores_size_and_class_of_the_matrix():
    assert rs.select_specialists(_model(), "review", files=["a.css"], size="S").complexity is None


# --- Stage 6b Task 3: pick: one validation (IC-12) ---------------------------

LEVELS = ("Low", "High")
ROW = {"Low": "ui-reviewer", "High": "code-reviewer"}
MATRIX = {size: dict(ROW) for size in ("S", "M", "L", "XL")}
ONE = {"id": "ui", "paths": ["**/*.css"], "roles": ["ui-reviewer"]}


def _one(source="framework", rule=ONE, **entry):
    if source == "framework":
        entry = {"matrix": MATRIX, "fallback": {"ui-reviewer": "code-reviewer"}, **entry}
    return rs.selection_findings({"implement": {"pick": "one", "rules": [rule], **entry}}, {},
                                 known_roles=KNOWN, source=source, path="selections", levels=LEVELS)


def test_valid_single_choice_selection():
    assert _one() == []
    assert _one(rule={**ONE, "complexity": ["Low"], "sizes": ["S"]}) == []
    assert _one(rule={"id": "w", "when": "Umbau", "roles": ["ui-reviewer"]}) == []


def _matrix(**rows):
    return {"matrix": {**MATRIX, **rows}}


@pytest.mark.parametrize("call,text", [
    (dict(rule={"id": "s", "sizes": ["S"], "complexity": ["Low"], "roles": ["ui-reviewer"]}), "condition"),
    (dict(rule={**ONE, "complexity": ["Mid"]}), "Mid"),
    (_matrix(S={"Low": "ui-reviewer"}), "matrix.S"),
    (_matrix(S={**ROW, "Mid": "ui-reviewer"}), "matrix.S"),
    (_matrix(S={**ROW, "Low": "nobody"}), "nobody"),
    (_matrix(S={**ROW, "Low": "orchestrator"}), "orchestrator"),
    (_matrix(XS=ROW), "matrix"),
    (dict(matrix=None), "matrix"),
    (dict(fallback={"nobody": "ui-reviewer"}), "nobody"),
    (dict(source="extension", matrix=MATRIX), "matrix"),
    (dict(source="extension", fallback={}), "fallback"),
])
def test_invalid_single_choice_selection(call, text):
    found = _one(**call)
    assert found and text in found[0], found


def test_framework_ids_never_use_the_project_prefix():
    model = _model()
    ids = [c["id"] for level in model.complexity["levels"].values() for c in level["criteria"]]
    assert not [name for name in [*ids, *model.complexity["order"]] if name.startswith("x-")]


# --- Stage 6b Task 4: rating line and matrix (IC-13, IC-17) ------------------

LOGIN = ("src/auth/login.ts",)


def _line(size="S/1", level="C2", criterion="behaviour", via="matrix", role="junior-developer"):
    return (f'rating: size={size} complexity={level} criterion={criterion} evidence="x" '
            f"via={via} role={role}")


AUTH = dict(level="C4", criterion="path-floor")


@pytest.mark.parametrize("line,files", [
    ('rating: size=S/2 complexity=C4 criterion=access evidence="src/auth/login.ts prüft Rollen" '
     "via=matrix role=senior-developer", ()),
    ('rating: size=M/? complexity=C2 criterion=unknown evidence="Auftrag nennt keine Stelle, '
     'explorer ohne Fund" via=matrix role=developer', ()),
    ('rating: size=S/1 complexity=C2 criterion=behaviour evidence="Nachbesserung aus Review-Runde 1" '
     "via=stage role=frontend-component-engineer", ()),
    (_line(via="rule:frontend", role="frontend-component-engineer"), ("src/ui/Form.tsx",)),
    (_line(size="XL/30", level="C3", criterion="runtime", via="fallback", role="senior-developer"), ()),
    (_line(via="plan", role="developer"), ()),                                   # above the cell
    (_line(via="plan", role="frontend-component-engineer"), ()),                 # specialist, default class
    (_line(size="XL/30", level="C3", criterion="runtime", via="plan", role="senior-developer"), ()),
    (_line(via="matrix", role="senior-developer", **AUTH), LOGIN),
    (_line(via="stage", role="developer", **AUTH), LOGIN),
])
def test_valid_rating_lines(line, files):
    assert rs.check_rating(_model(), line, files=files) == []


@pytest.mark.parametrize("line,files,text", [
    (_line().replace(' evidence="x"', ""), (), "malformed"),
    (_line(level="C9"), (), "C9"),
    (_line(criterion="access"), (), "criterion"),
    (_line(level="C3", criterion="none", role="senior-developer"), (), "criterion"),
    (_line(level="C1", criterion="unknown"), (), "criterion"),
    (_line(criterion="path-floor"), (), "criterion"),
    (_line(**AUTH, role="senior-developer"), ("src/a.py",), "criterion"),
    (_line(size="S/3"), (), "size"),
    (_line(size="M/2", role="developer"), (), "size"),
    (_line(role="senior-developer"), LOGIN, "floor"),
    (_line(via="guess"), (), "via"),
    (_line(role="developer"), (), "junior-developer"),
    (_line(size="L/12", level="C1", criterion="same-pattern", via="rule:refactoring",
           role="refactoring-specialist"), (), "refactoring"),
    (_line(via="rule:nope"), (), "nope"),
    (_line(via="rule:frontend", role="frontend-component-engineer"), ("src/a.py",), "frontend"),
    (_line(via="fallback", role="principal-developer"), (), "fallback"),
    (_line(via="plan", role="tester"), (), "selection"),
    (_line(via="stage", role="nobody"), (), "nobody"),
    (_line(via="plan", role="developer", **AUTH), LOGIN, "below"),
    (_line(via="plan", role="frontend-component-engineer", **AUTH), LOGIN, "specialist"),
])
def test_rating_violations(line, files, text):
    found = rs.check_rating(_model(), line, files=files)
    assert any(text in message for message in found), found


def test_plan_with_an_inactive_role_is_reported():
    assert "not active" in rs.check_rating(_model("developer"), _line(via="plan", role="developer"))[0]


def test_size_limits_of_the_project_count():
    model = replace(_model(), size_limits={"S": 3, "M": 8, "L": 20, "XL": None})
    assert rs.check_rating(model, _line(size="S/3")) == []


def test_fallback_cycle_ends_before_the_first_repeat():
    entry = {"pick": "one", "rules": [], "matrix": {"S": {"C2": "ghost-a"}},
             "fallback": {"ghost-a": "ghost-b", "ghost-b": "ghost-a"}}
    assert rs.cell_chain(entry, "S", "C2") == ("ghost-a", "ghost-b")
    model = replace(_model(), selections={"implement": entry})
    assert rs.cell_role(model, entry, "S", "C2") is None
    result = rs.select_specialists(model, "implement", files=[], size="S", complexity="C2")
    assert (result.roles, result.reasons) == ((), {})


def test_plan_problem_without_matrix_does_not_fail():
    model = _model()
    entry = {"rules": [{"roles": ["developer"]}], "fallback": {}}
    assert rs._plan_problem(model, entry, (), "C2", "developer") is None


def test_matrix_line_shows_every_effective_cell():
    assert rs.render_matrix(_model()) == (
        "S: C1–C2 `junior-developer`, C3–C4 `senior-developer`; "
        "M: C1–C2 `developer`, C3–C4 `senior-developer`; "
        "L: C1 `developer`, C2–C4 `senior-developer`; "
        "XL: C1 `developer`, C2 `senior-developer`, C3–C4 `principal-developer`")
    assert "S: C1–C2 `developer`, C3–C4" in rs.render_matrix(_model("junior-developer"))
