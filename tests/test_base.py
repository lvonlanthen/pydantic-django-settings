from collections.abc import Callable
from typing import Annotated
from typing import Any
from typing import ClassVar

import pytest
from django.core.exceptions import ImproperlyConfigured
from pydantic import BeforeValidator
from pydantic import ValidationError
from pydantic_settings import NoDecode

from pydantic_django_settings import split_comma_separated
from pydantic_django_settings.base import CommaSeparatedList
from pydantic_django_settings.base import DjangoSettings


class Settings(DjangoSettings):
    SECRET_KEY: str = "default"
    DEBUG_TOOLBAR: bool = False
    ALLOWED_HOSTS: CommaSeparatedList = []


class OtherSequences(DjangoSettings):
    PORTS: Annotated[list[int], NoDecode, BeforeValidator(split_comma_separated)] = []
    LANGUAGES: Annotated[tuple[str, ...], NoDecode, BeforeValidator(split_comma_separated)] = ()
    TAGS: Annotated[set[str], NoDecode, BeforeValidator(split_comma_separated)] = set()


def test_fields_are_read_with_the_django_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DJANGO_SECRET_KEY", "from-env")
    assert Settings().SECRET_KEY == "from-env"


def test_variable_names_are_case_sensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    monkeypatch.setenv("django_secret_key", "from-env")
    assert Settings().SECRET_KEY == "default"


def test_empty_variables_count_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DJANGO_DEBUG_TOOLBAR", "")
    assert Settings().DEBUG_TOOLBAR is False


def test_wrong_values_are_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DJANGO_DEBUG_TOOLBAR", "maybe")
    with pytest.raises(ValidationError):
        Settings()


def test_comma_separated_list_splits_strips_and_drops_empty_items(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", " a.example.ch, ,b.example.ch ")
    assert Settings().ALLOWED_HOSTS == ["a.example.ch", "b.example.ch"]


def test_comma_separated_list_default_is_used_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DJANGO_ALLOWED_HOSTS", raising=False)
    assert Settings().ALLOWED_HOSTS == []


def test_comma_separated_list_accepts_a_list_given_directly() -> None:
    assert Settings(ALLOWED_HOSTS=["x.example.ch"]).ALLOWED_HOSTS == ["x.example.ch"]


def test_split_comma_separated_serves_other_sequence_types(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DJANGO_PORTS", "80, 443")
    monkeypatch.setenv("DJANGO_LANGUAGES", "de,fr")
    monkeypatch.setenv("DJANGO_TAGS", "a,b,a")
    settings = OtherSequences()
    assert settings.PORTS == [80, 443]
    assert settings.LANGUAGES == ("de", "fr")
    assert sorted(settings.TAGS) == ["a", "b"]


def allow_all(request: Any) -> bool:
    return True


class PlainMixin:
    def MIDDLEWARE(self) -> list[str]:
        return ["corsheaders.middleware.CorsMiddleware"]


def test_defining_a_class_with_an_uppercase_method_is_rejected() -> None:
    with pytest.raises(ImproperlyConfigured, match=r"^Development\.MIDDLEWARE is a method.*@property.*@staticmethod"):

        class Development(DjangoSettings):
            def MIDDLEWARE(self) -> list[str]:
                return ["corsheaders.middleware.CorsMiddleware"]


def test_defining_a_class_with_an_uppercase_classmethod_is_rejected() -> None:
    with pytest.raises(ImproperlyConfigured, match=r"^Development\.INSTALLED_APPS is a method"):

        class Development(DjangoSettings):
            @classmethod
            def INSTALLED_APPS(cls) -> list[str]:
                return ["django.contrib.admin"]


def test_defining_a_class_with_a_plain_function_in_a_classvar_is_rejected() -> None:
    with pytest.raises(ImproperlyConfigured, match=r"^Development\.PERMISSION_CALLBACK is a method"):

        class Development(DjangoSettings):
            PERMISSION_CALLBACK: ClassVar[Callable[..., bool]] = allow_all


def test_defining_a_class_that_inherits_an_uppercase_method_from_a_plain_mixin_is_rejected() -> None:
    with pytest.raises(ImproperlyConfigured, match=r"^Development\.MIDDLEWARE is a method"):

        class Development(PlainMixin, DjangoSettings):
            pass


def test_defining_a_class_that_overrides_an_inherited_uppercase_method_is_accepted() -> None:
    class Development(PlainMixin, DjangoSettings):
        MIDDLEWARE: ClassVar[list[str]] = []  # type: ignore[assignment]

    assert Development().MIDDLEWARE == []


def test_defining_a_class_with_callable_settings_is_accepted() -> None:
    class Development(DjangoSettings):
        PERMISSION_CALLBACK: ClassVar[Callable[..., bool]] = staticmethod(allow_all)
        HANDLER_CLASS: ClassVar[type[PlainMixin]] = PlainMixin

        @staticmethod
        def SHOW_TOOLBAR(request: Any) -> bool:
            return False

        @property
        def DATABASES(self) -> dict[str, Any]:
            return {}

    assert Development.PERMISSION_CALLBACK is allow_all


def test_post_setup_is_a_no_op() -> None:
    DjangoSettings().post_setup()
