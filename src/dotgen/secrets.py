from typing import Literal, get_args

SecretKey = Literal[
    "GIT_USER_NAME",
    "GIT_USER_EMAIL",
    "AWS_ACCOUNT_ID",
    "KUBE_CONTEXT",
]

DESCRIPTIONS: dict[str, str] = {
    "GIT_USER_NAME": "Full name for git commits",
    "GIT_USER_EMAIL": "Email for git commits",
    "AWS_ACCOUNT_ID": "12-digit AWS account number",
    "KUBE_CONTEXT": "Default kubectl context name",
}


def all_keys() -> tuple[str, ...]:
    return get_args(SecretKey)
