from __future__ import annotations

import argparse
import os
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from lattice_digest.artifact_paths import daily_digest_path, list_digest_markdown


REQUIRED_ENV = (
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "DIGEST_EMAIL_FROM",
    "DIGEST_EMAIL_TO",
)
LEGACY_ENV_ALIASES = {
    "SMTP_USERNAME": "SMTP_USER",
    "DIGEST_EMAIL_FROM": "MAIL_FROM",
    "DIGEST_EMAIL_TO": "MAIL_TO",
}


def project_root() -> Path:
    return PROJECT_ROOT


def find_latest_digest(digests_dir: Path) -> Path | None:
    candidates = list_digest_markdown(digests_dir, "daily")
    return candidates[-1] if candidates else None


def missing_env(env: dict[str, str]) -> list[str]:
    return [name for name in REQUIRED_ENV if not env.get(name)]


def normalize_env(env: dict[str, str]) -> dict[str, str]:
    normalized = dict(env)
    for canonical, legacy in LEGACY_ENV_ALIASES.items():
        if not normalized.get(canonical) and normalized.get(legacy):
            normalized[canonical] = normalized[legacy]
    return normalized


def _mail_recipients(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def send_digest_email(digest_path: Path, env: dict[str, str]) -> None:
    digest_date = digest_path.stem
    body = digest_path.read_text(encoding="utf-8")

    try:
        smtp_port = int(env["SMTP_PORT"])
    except ValueError as exc:
        raise ValueError("SMTP_PORT must be an integer") from exc

    recipients = _mail_recipients(env["DIGEST_EMAIL_TO"])
    if not recipients:
        raise ValueError("DIGEST_EMAIL_TO must contain at least one recipient")

    message = EmailMessage()
    message["Subject"] = f"格密码论文日报 - {digest_date}"
    message["From"] = env["DIGEST_EMAIL_FROM"]
    message["To"] = ", ".join(recipients)
    message.set_content(body)

    with smtplib.SMTP(env["SMTP_HOST"], smtp_port, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(env["SMTP_USERNAME"], env["SMTP_PASSWORD"])
        smtp.send_message(message)


def main(report_date: str | None = None) -> int:
    env = normalize_env(dict(os.environ))
    missing = missing_env(env)
    if missing:
        print("missing SMTP configuration: " + ", ".join(missing), file=sys.stderr)
        return 1

    root = project_root() / "digests"
    try:
        digest_path = daily_digest_path(report_date, root=root) if report_date else find_latest_digest(root)
    except ValueError as exc:
        print(f"invalid digest date: {exc}", file=sys.stderr)
        return 1
    if digest_path is None or not digest_path.is_file():
        print(f"no digest found: {digest_path or root / 'YYYY/daily/YYYY-MM-DD.md'}", file=sys.stderr)
        return 1

    try:
        send_digest_email(digest_path, env)
    except Exception as exc:  # noqa: BLE001 - surface SMTP failures without printing secrets.
        print(f"failed to send email: {exc}", file=sys.stderr)
        return 1

    print(f"sent email to {env['DIGEST_EMAIL_TO']}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Email one daily digest.")
    parser.add_argument("--date", help="Send the canonical report for this exact date.")
    raise SystemExit(main(parser.parse_args().date))
