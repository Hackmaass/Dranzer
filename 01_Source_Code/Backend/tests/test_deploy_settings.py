"""The deploy copies GitHub secrets to the server's .env. A pretend server with made-up values: no network."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from dotenv import dotenv_values
import pytest

ROOT = Path(__file__).resolve().parents[2]
FROM_GITHUB = [
    "DEMO_OFFICER_PASSCODE",
    "SARVAM_API_KEY",
    "GEMINI_API_KEY",
    "TWILIO_API_KEY_SID",
    "TWILIO_API_KEY_SECRET",
    "TWILIO_VERIFY_SERVICE_SID",
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "LANGFUSE_BASE_URL",
    "TWILIO_ACCOUNT_SID",
    "TWILIO_AUTH_TOKEN",
    "TWILIO_FROM_NUMBER",
    "GMAIL_ADDRESS",
    "GMAIL_APP_PASSWORD",
    "WORK_ORDER_EMAIL_TO",
    "TEST_CONTACTS",
    "GOOGLE_MAPS_API_KEY",
    "TWILIO_WHATSAPP_FROM",
    "SUPERVISOR_PHONES",
    "SUPERVISOR_EMAILS",
    "WHATSAPP_GATEWAY_SECRET",
    "EMAIL_INTAKE_TO",
    "TEXTBEE_API_KEY",
    "TEXTBEE_WEBHOOK_SECRET",
]
# Some values are told apart by how they begin.
MADE_UP = {
    "LANGFUSE_PUBLIC_KEY": "pk-lf-a-new-made-up-value",
    "LANGFUSE_SECRET_KEY": "sk-lf-a-new-made-up-value",
    "LANGFUSE_BASE_URL": "https://made-up.langfuse.invalid",
    "TWILIO_ACCOUNT_SID": "ACa-new-made-up-value",
    "TWILIO_FROM_NUMBER": "+15005550006",
    "TWILIO_WHATSAPP_FROM": "+15005550007",
    "TEST_CONTACTS": "+919876543210,+919876543211",
}
OLD_ENV = """APP_ENV=production
JWT_SECRET=made-up-made-up-made-up-made-up-1
CITIZEN_IDENTITY_PEPPER=made-up-made-up-made-up-made-up-2
DATABASE_URL=postgresql://made-up@localhost/made-up
CITIZEN_OTP_PROVIDER=twilio
GEMINI_MODEL=gemini-3.5-flash-lite
ANONYMOUS_SESSION_MAX_REQUESTS=200
CITIZEN_OTP_NETWORK_MAX_ATTEMPTS=200
NOTIFICATION_MODE=mock
PUBLIC_BASE_URL=https://the-server.invalid
DEMO_SERVER_URL=http://demo:8000
SARVAM_API_KEY=the-old-made-up-one
DEMO_OFFICER_PASSCODE=the-old-made-up-passcode
"""
# Writes down every call. The settings check fails when a test asks for it.
DOCKER = """#!/usr/bin/env bash
echo "$*" >> "$HOME/docker-calls"
case "$*" in *validate_security_config*) [ -z "${BAD_SETTINGS:-}" ] ;; *"deps demo") [ -z "${NO_DEMO:-}" ] ;; *) echo an-answer ;; esac
"""
# Google, Langfuse, Twilio and Gmail, asked whether they know the new keys.
CURL = """#!/usr/bin/env bash
echo "$*" >> "$HOME/curl-calls"
input="$(cat)"
echo "$input" >> "$HOME/curl-input"
case "$* $input" in
  *smtp.gmail.com*) exit "${GMAIL_SAYS:-0}" ;;
  *googleapis*) printf %s "${GOOGLE_SAYS:-200}" ;;
  *twilio*) printf %s "${TWILIO_SAYS:-200}" ;;
  *) printf %s "${LANGFUSE_SAYS:-200}" ;;
esac
"""


def _bash() -> str | None:
    if os.name != "nt":
        return shutil.which("bash")
    # The bash that Windows itself offers starts Linux and cannot see these folders. Git brings the right one.
    git = shutil.which("git")
    return next((str(p / "bin/bash.exe") for p in Path(git or "").parents if (p / "bin/bash.exe").exists()), None)


BASH = _bash()


class Server:
    def __init__(self, home: Path) -> None:
        self.home, self.app = home, home / "Hackfusion-4.0"
        scripts = self.app / ".github/scripts"
        scripts.mkdir(parents=True)
        for script in (ROOT / "Other_Files/.github/scripts").glob("*.sh"):  # a Windows copy may have \r\n, the server does not
            (scripts / script.name).write_bytes(script.read_bytes().replace(b"\r\n", b"\n"))
        (self.app / ".env").write_bytes(OLD_ENV.encode())
        (home / "tools").mkdir()
        for name, script in (("docker", DOCKER), ("curl", CURL)):
            (home / "tools" / name).write_bytes(script.encode())
            (home / "tools" / name).chmod(0o755)
        # Bash on Windows puts its own programs first. This is read at the start of every script.
        (home / "first.sh").write_bytes(b'export PATH="$HOME/tools:$PATH"\n')

    def deploy(self, **secrets: str) -> subprocess.CompletedProcess:
        pretend = {"HOME": str(self.home), "BASH_ENV": str(self.home / "first.sh"), "NOTIFICATION_MODE": ""}
        env = {**os.environ, **pretend, **dict.fromkeys(FROM_GITHUB, ""), **secrets}
        script = str(self.app / ".github/scripts/ec2_deploy.sh")
        return subprocess.run(
            [BASH, script, "true", "false"], env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=90
        )

    @property
    def env_text(self) -> str:
        return (self.app / ".env").read_bytes().decode()

    @property
    def docker_calls(self) -> str:
        return (self.home / "docker-calls").read_text()

    def assert_untouched(self, run: subprocess.CompletedProcess) -> None:
        assert run.returncode != 0
        assert self.env_text == OLD_ENV
        assert "compose up" not in self.docker_calls
        assert not list(self.app.glob(".env.*")), "a copy of the settings was left behind"


@pytest.fixture
def server(tmp_path: Path) -> Server:
    if BASH is None:
        pytest.skip("needs bash")
    return Server(tmp_path)


def test_github_secrets_replace_the_servers_values(server: Server) -> None:
    new = {name: f"a-new-made-up-value-{number}" for number, name in enumerate(FROM_GITHUB)} | MADE_UP
    run = server.deploy(**new)
    assert run.returncode == 0, run.stdout + run.stderr
    now = dotenv_values(server.app / ".env", interpolate=False)
    assert {name: now[name] for name in FROM_GITHUB} == new
    assert server.env_text.startswith(OLD_ENV), "the other settings must stay as they are"
    assert "compose up -d --no-deps backend" in server.docker_calls
    assert "a-new-made-up-value" not in run.stdout + run.stderr


def test_the_browser_version_of_the_app_may_call_the_server(server: Server) -> None:
    address = "https://nivaran-nanded.vercel.app"
    old = f"{OLD_ENV}ALLOWED_ORIGINS=https://dashboard.invalid,http://localhost:8081\n"
    (server.app / ".env").write_bytes(old.encode())
    for _ in range(2):  # The second deploy changes nothing any more.
        assert server.deploy().returncode == 0
        assert server.env_text == f"{old}ALLOWED_ORIGINS=https://dashboard.invalid,http://localhost:8081,{address}\n"


def test_a_missing_secret_keeps_the_servers_value(server: Server) -> None:
    run = server.deploy(DEMO_OFFICER_PASSCODE="  \n")
    assert run.returncode == 0, run.stdout + run.stderr
    assert server.env_text == OLD_ENV


@pytest.mark.parametrize("answer", ["400", "401", "403", "000"])
def test_a_gemini_key_that_google_does_not_accept_is_not_copied(server: Server, answer: str) -> None:
    run = server.deploy(GEMINI_API_KEY="a-made-up-gemini-key", SARVAM_API_KEY="a-new-made-up-value", GOOGLE_SAYS=answer)
    assert run.returncode == 0, run.stdout + run.stderr
    now = dotenv_values(server.app / ".env", interpolate=False)
    assert "GEMINI_API_KEY" not in now and now["SARVAM_API_KEY"] == "a-new-made-up-value"
    assert "::warning::" in run.stdout and "GEMINI_API_KEY" in run.stdout


def test_a_good_gemini_key_is_copied_and_never_shown(server: Server) -> None:
    run = server.deploy(GEMINI_API_KEY="a-made-up-gemini-key")
    assert dotenv_values(server.app / ".env", interpolate=False)["GEMINI_API_KEY"] == "a-made-up-gemini-key"
    assert "a-made-up-gemini-key" in (server.home / "curl-input").read_text(), "Google was asked about this key"
    seen = run.stdout + run.stderr + (server.home / "curl-calls").read_text()
    assert "a-made-up-gemini-key" not in seen, "other programs on the server could read a command line"


@pytest.mark.parametrize("passcode", ["fifteen-letters", "   too-short   \n"])
def test_a_short_passcode_stops_the_deploy_before_anything_changes(server: Server, passcode: str) -> None:
    run = server.deploy(DEMO_OFFICER_PASSCODE=passcode, SARVAM_API_KEY="a-new-made-up-value")
    server.assert_untouched(run)
    assert "compose build" not in server.docker_calls
    assert "DEMO_OFFICER_PASSCODE" in run.stdout and "16" in run.stdout
    assert passcode.strip() not in run.stdout + run.stderr


def test_special_characters_in_the_passcode_arrive_unchanged(server: Server) -> None:
    """Docker Compose gives $ and # in a plain value a meaning of its own, but not between single quotes."""
    passcode = 'Nanded $made #up "2026"'
    assert server.deploy(DEMO_OFFICER_PASSCODE=f" {passcode}\n").returncode == 0
    assert server.env_text == f"{OLD_ENV}DEMO_OFFICER_PASSCODE='{passcode}'\n"


@pytest.mark.parametrize(
    "name, wrong",
    [
        ("LANGFUSE_PUBLIC_KEY", "cmmadeupprojectid0000000"),
        ("LANGFUSE_PUBLIC_KEY", "sk-lf-made-up"),
        ("LANGFUSE_SECRET_KEY", "pk-lf-made-up"),
    ],
)
def test_a_project_id_instead_of_a_langfuse_key_is_not_copied(server: Server, name: str, wrong: str) -> None:
    """Traces are not worth stopping a deploy for, but the wrong value must be easy to notice."""
    run = server.deploy(**{**MADE_UP, name: wrong})
    assert run.returncode == 0, run.stdout + run.stderr
    assert name not in dotenv_values(server.app / ".env", interpolate=False)
    assert f"::warning::{name}" in run.stdout and "API Keys" in run.stdout and wrong not in run.stdout + run.stderr


OLD_PAIR = "LANGFUSE_PUBLIC_KEY=pk-lf-the-old-one\nLANGFUSE_SECRET_KEY=sk-lf-the-old-one\n"


def _with_old_pair(server: Server) -> str:
    (server.app / ".env").write_bytes((OLD_ENV + OLD_PAIR).encode())
    return OLD_ENV + OLD_PAIR


@pytest.mark.parametrize("answer", ["401", "403", "500", "000"])
def test_half_a_new_langfuse_pair_never_breaks_the_old_one(server: Server, answer: str) -> None:
    """On 27 December the project ID was saved as public key, so only the new secret key was copied."""
    old = _with_old_pair(server)
    run = server.deploy(LANGFUSE_PUBLIC_KEY="cmmadeupprojectid0000000", LANGFUSE_SECRET_KEY="sk-lf-the-new-one", LANGFUSE_SAYS=answer)
    assert run.returncode == 0, run.stdout + run.stderr
    assert server.env_text == old
    asked = (server.home / "curl-input").read_text()
    assert "pk-lf-the-old-one:sk-lf-the-new-one" in asked, "Langfuse was asked about the pair that would be on the server"
    seen = run.stdout + run.stderr + (server.home / "curl-calls").read_text()
    assert "the-new-one" not in seen and "the-old-one" not in seen
    assert "::warning::Langfuse" in run.stdout


def test_a_langfuse_pair_that_works_is_copied(server: Server) -> None:
    _with_old_pair(server)
    assert server.deploy(LANGFUSE_PUBLIC_KEY="pk-lf-the-new-one", LANGFUSE_SECRET_KEY="sk-lf-the-new-one").returncode == 0
    now = dotenv_values(server.app / ".env", interpolate=False)
    assert (now["LANGFUSE_PUBLIC_KEY"], now["LANGFUSE_SECRET_KEY"]) == ("pk-lf-the-new-one", "sk-lf-the-new-one")
    assert "https://cloud.langfuse.com/api/public/projects" in (server.home / "curl-calls").read_text()


@pytest.mark.parametrize("sign", ["'", "\\", "\n"])
def test_a_value_that_cannot_be_copied_exactly_stops_the_deploy(server: Server, sign: str) -> None:
    run = server.deploy(DEMO_OFFICER_PASSCODE=f"a-made-up-passcode{sign}with-a-bad-sign")
    server.assert_untouched(run)
    assert "DEMO_OFFICER_PASSCODE" in run.stdout and "made-up" not in run.stdout + run.stderr


def test_a_failed_settings_check_puts_the_old_settings_back(server: Server) -> None:
    server.assert_untouched(server.deploy(DEMO_OFFICER_PASSCODE="a-new-made-up-value", BAD_SETTINGS="1"))


def test_the_same_secret_is_written_only_once(server: Server) -> None:
    server.deploy(SARVAM_API_KEY="a-new-made-up-value")
    first = server.env_text
    assert server.deploy(SARVAM_API_KEY="a-new-made-up-value").returncode == 0
    assert server.env_text == first


def test_the_workflow_hands_over_every_secret() -> None:
    workflow = (ROOT / "Other_Files/.github/workflows/ci-cd.yml").read_text(encoding="utf-8")
    assert re.search(r"^ +envs: (.+)$", workflow, re.M).group(1).split(",") == [*FROM_GITHUB, "NOTIFICATION_MODE"]
    assert [n for n in FROM_GITHUB if f"{n}: ${{{{ secrets.{n} }}}}" not in workflow] == []
    assert "NOTIFICATION_MODE: ${{ vars.NOTIFICATION_MODE }}" in workflow, "everybody in the project can see which mode is on"


# ------------------------------------------------------------------ calls, messages and emails
@pytest.mark.parametrize(
    "variable, before, now",
    [("", "mock", "mock"), ("", "live", "mock"), ("yes", "mock", "mock"), ("LIVE", "mock", "mock"), ("live", "mock", "live")],
)
def test_nobody_is_contacted_unless_the_github_variable_says_live(server: Server, variable: str, before: str, now: str) -> None:
    (server.app / ".env").write_bytes(OLD_ENV.replace("MODE=mock", f"MODE={before}").encode())
    run = server.deploy(NOTIFICATION_MODE=variable)
    assert run.returncode == 0, run.stdout + run.stderr
    assert dotenv_values(server.app / ".env", interpolate=False)["NOTIFICATION_MODE"] == now
    assert f"NOTIFICATION_MODE: {now}" in run.stdout


@pytest.mark.parametrize("answer", ["401", "404", "000"])
def test_twilio_keys_that_do_not_belong_together_are_not_copied(server: Server, answer: str) -> None:
    pair = "TWILIO_ACCOUNT_SID=ACthe-old-one\nTWILIO_AUTH_TOKEN=the-old-token\n"
    (server.app / ".env").write_bytes((OLD_ENV + pair).encode())
    run = server.deploy(TWILIO_AUTH_TOKEN="the-new-token", TWILIO_FROM_NUMBER="+15005550006", TWILIO_SAYS=answer)
    assert run.returncode == 0, run.stdout + run.stderr
    assert server.env_text == f"{OLD_ENV}{pair}TWILIO_FROM_NUMBER='+15005550006'\n"
    assert "ACthe-old-one:the-new-token" in (server.home / "curl-input").read_text(), "asked about what would be on the server"
    assert "::warning::Twilio" in run.stdout
    assert "the-new-token" not in run.stdout + run.stderr + (server.home / "curl-calls").read_text()


@pytest.mark.parametrize("name, wrong", [("TWILIO_ACCOUNT_SID", "SKmade-up"), ("TWILIO_FROM_NUMBER", "made-up")])
def test_a_wrong_kind_of_twilio_value_is_not_copied(server: Server, name: str, wrong: str) -> None:
    run = server.deploy(**{name: wrong})
    assert run.returncode == 0 and server.env_text == OLD_ENV
    assert f"::warning::{name}" in run.stdout and wrong not in run.stdout


def test_a_gmail_login_that_google_refuses_is_not_copied(server: Server) -> None:
    """Only the login is tried. No email is sent."""
    mail = {"GMAIL_ADDRESS": "made-up@example.org", "GMAIL_APP_PASSWORD": "abcd efgh ijkl mnop"}
    run = server.deploy(**mail, WORK_ORDER_EMAIL_TO="department@example.org", GMAIL_SAYS="67")
    assert run.returncode == 0, run.stdout + run.stderr
    assert server.env_text == f"{OLD_ENV}WORK_ORDER_EMAIL_TO='department@example.org'\n"
    assert "::warning::Gmail" in run.stdout
    assert "made-up@example.org:abcdefghijklmnop" in (server.home / "curl-input").read_text()
    assert not re.search("mail-from|mail-rcpt|upload", (server.home / "curl-calls").read_text())
    assert "abcd" not in run.stdout + run.stderr + (server.home / "curl-calls").read_text()


def test_when_gmail_cannot_be_asked_the_login_is_copied_with_a_warning(server: Server) -> None:
    run = server.deploy(GMAIL_ADDRESS="made-up@example.org", GMAIL_APP_PASSWORD="abcd efgh ijkl mnop", GMAIL_SAYS="28")
    assert run.returncode == 0 and "::warning::Gmail" in run.stdout
    assert dotenv_values(server.app / ".env", interpolate=False)["GMAIL_ADDRESS"] == "made-up@example.org"


def test_a_server_without_its_public_address_gets_it(server: Server) -> None:
    """Twilio opens our address during a call and signs it."""
    (server.app / ".env").write_bytes(OLD_ENV.replace("PUBLIC_BASE_URL=https://the-server.invalid\n", "").encode())
    assert server.deploy().returncode == 0
    assert dotenv_values(server.app / ".env", interpolate=False)["PUBLIC_BASE_URL"] == "https://nivaran.3.105.246.159.sslip.io"


def test_the_website_builds_the_same_from_the_repository_or_its_folder():
    """Vercel reads only the vercel.json of its Root Directory, so the two files must agree."""
    top, folder = (json.loads((ROOT / f / "vercel.json").read_text(encoding="utf-8")) for f in ("Other_Files", "Frontend"))
    assert (top["rewrites"], top["headers"]) == (folder["rewrites"], folder["headers"])
    assert top["buildCommand"] == f"cd frontend && {folder['buildCommand']}"
    assert top["outputDirectory"] == f"frontend/{folder['outputDirectory']}"


def test_the_demo_server_can_reach_nothing_real() -> None:
    """The second server for the guided demo gets no settings of the real one, and nobody outside can open it."""
    text = (ROOT / "Other_Files/docker-compose.yml").read_text(encoding="utf-8").replace("\r\n", "\n")
    demo = re.search(r"\n  demo:\n((?:    .*\n|\n)+)", text).group(1)
    for never in ("env_file", "ports:", "volumes:", "DATABASE_URL", "API_KEY", "TWILIO", "live"):
        assert never not in demo, never
    assert "mem_limit: 400m" in demo
    given = dict(re.findall(r"^      ([A-Z_]+): \"?([^\"\n]*)\"?$", demo, re.M))
    from app.config import Settings

    cfg = Settings(_env_file=None, **{name.lower(): value for name, value in given.items()})
    cfg.validate_security_config()
    assert cfg.opens_roles and not cfg.is_live and cfg.dev_citizen_mock_otp == "123456" and not cfg.demo_server_url


def test_the_real_server_knows_where_the_demo_is_and_starts_it_last(server: Server) -> None:
    (server.app / ".env").write_bytes(OLD_ENV.replace("DEMO_SERVER_URL=http://demo:8000\n", "").encode())
    run = server.deploy()
    assert run.returncode == 0, run.stdout + run.stderr
    assert dotenv_values(server.app / ".env")["DEMO_SERVER_URL"] == "http://demo:8000"
    calls = server.docker_calls
    assert calls.index("compose up -d --no-deps backend") < calls.index("compose up -d --build --no-deps demo")


def test_a_demo_that_does_not_start_never_stops_the_deploy(server: Server) -> None:
    run = server.deploy(NO_DEMO="1")
    assert run.returncode == 0, run.stdout + run.stderr
    assert "::warning::The demo" in run.stdout
