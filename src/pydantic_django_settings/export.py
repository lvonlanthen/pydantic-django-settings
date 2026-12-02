import inspect
from typing import Any

from django.core.exceptions import ImproperlyConfigured
from pydantic import Secret
from pydantic import SecretBytes
from pydantic import SecretStr

from pydantic_django_settings.base import DjangoSettings
from pydantic_django_settings.base import method_setting_message


# SecretStr and SecretBytes do not inherit from the generic Secret, they only share a private base class.
SECRET_TYPES = (Secret, SecretStr, SecretBytes)


def unwrap_secrets(value: Any) -> Any:
    """Return the value with every pydantic secret replaced by its plain value, recursively through containers."""
    if isinstance(value, SECRET_TYPES):
        return value.get_secret_value()
    if isinstance(value, dict):
        return {key: unwrap_secrets(item) for key, item in value.items()}
    if isinstance(value, list):
        return [unwrap_secrets(item) for item in value]
    if isinstance(value, tuple):
        return tuple(unwrap_secrets(item) for item in value)
    return value


def django_settings(settings: DjangoSettings, name: str) -> dict[str, Any]:
    """
    Return the Django settings of a settings class instance.

    These are its uppercase attributes, which is Django's own rule for what counts as a setting in a settings module,
    with secrets unwrapped, plus ``SETTINGS_CLASS`` holding the name the instance was selected by.

    An uppercase method raises ``ImproperlyConfigured``: Django would receive the bound method where it expects the
    value, and fail far from the setting. ``DjangoSettings`` already rejects such methods when the class is defined;
    this is the backstop for what that cannot see, e.g. a function attached to the class afterwards.
    """
    exported: dict[str, Any] = {}
    for attr in dir(settings):
        if not attr.isupper():
            continue
        value = getattr(settings, attr)
        if inspect.ismethod(value) and (value.__self__ is settings or value.__self__ is type(settings)):
            raise ImproperlyConfigured(method_setting_message(name, attr))
        exported[attr] = unwrap_secrets(value)
    exported["SETTINGS_CLASS"] = name
    return exported
