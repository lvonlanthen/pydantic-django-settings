import inspect
from types import FunctionType
from typing import Annotated
from typing import Any

from django.core.exceptions import ImproperlyConfigured
from pydantic import BeforeValidator
from pydantic_settings import BaseSettings
from pydantic_settings import NoDecode
from pydantic_settings import SettingsConfigDict


def split_comma_separated(value: Any) -> Any:
    """Split a comma separated string into its stripped, non-empty items; pass anything else through."""
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


CommaSeparatedList = Annotated[list[str], NoDecode, BeforeValidator(split_comma_separated)]
"""A list setting given as a comma separated string in the environment, where pydantic-settings would expect JSON."""


def method_setting_message(name: str, attr: str) -> str:
    """Return the error for an uppercase method ``attr`` of the settings class ``name``."""
    return (
        f"{name}.{attr} is a method, so Django would receive the method instead of a value; declare it as a "
        f"@property to compute the setting, or as a @staticmethod to export a callable"
    )


class DjangoSettings(BaseSettings):
    """
    Base class of every settings class.

    Every uppercase attribute is exported as a Django setting by ``setup``. There are three kinds:

    - ``ClassVar`` attributes are fixed per settings class and cannot be changed through the environment.
    - pydantic fields are read from the environment, through ``DJANGO_<FIELD>`` unless the field has a
      ``validation_alias``. Variable names are case sensitive, an empty variable counts as unset, and values are
      validated against the field type, so a wrong value aborts the startup instead of being ignored.
    - properties compute a setting from other attributes.

    An uppercase method is not a setting, because Django would receive the method instead of a value. Defining a
    settings class with one raises ``ImproperlyConfigured``, whether or not that class is the selected one. A setting
    that is itself a callable is declared as a ``staticmethod``.

    Lowercase attributes are inputs for computed settings and are not exported.
    """

    model_config = SettingsConfigDict(env_prefix="DJANGO_", case_sensitive=True, env_ignore_empty=True)

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        """
        Reject uppercase methods when a settings class is defined, so that every environment is checked on import.

        This looks at how each attribute is declared, inherited ones included. The export checks the actual values
        again, which also covers what is attached to a class after its definition.
        """
        super().__pydantic_init_subclass__(**kwargs)
        for attr in dir(cls):
            if attr.isupper() and isinstance(inspect.getattr_static(cls, attr), (FunctionType, classmethod)):
                raise ImproperlyConfigured(method_setting_message(cls.__name__, attr))

    def post_setup(self) -> None:
        """Hook that runs once the settings have been exported to Django, e.g. to initialise external SDKs."""
