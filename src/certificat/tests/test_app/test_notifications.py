import acme
import inject
import pytest
from django.urls import reverse

from certificat import notifications as notifs
from certificat.modules.acme import models as db
from certificat.settings.dynamic import (
    ApplicationSettings,
    NotificationEventConfig,
    NotificationSettings,
)
from certificat.tests.conftest import NewOrderRet
from certificat.tests.helpers import do_challenge, finalize_order

from ..conftest import notifications


def configure(monkeypatch, **kwargs):
    settings = inject.instance(ApplicationSettings)
    monkeypatch.setattr(settings, "notifications", NotificationSettings(**kwargs))
    return settings


def pytest_config(**kwargs):
    return NotificationEventConfig(services=["pytest://"], **kwargs)


@pytest.fixture
def order(acme_neworder) -> db.Order:
    new_order: NewOrderRet = acme_neworder()
    return db.Order.objects.get(name=new_order.response.uri.split("/")[-1])


class TestNotifications:
    @pytest.mark.slow
    @pytest.mark.withoutresponses
    @pytest.mark.django_db
    def test_finalization_success(
        self, monkeypatch, acme_client: acme.client.ClientV2, acme_neworder
    ):
        configure(
            monkeypatch,
            on_finalization_success=pytest_config(),
            on_finalization_error=pytest_config(),
        )

        new_order: NewOrderRet = acme_neworder()
        order = do_challenge(acme_client, new_order.response)
        finalized_order = finalize_order(acme_client, order)

        assert finalized_order.body.status.name == "valid"
        # A valid order should have a notification
        assert len(notifications) == 1


@pytest.mark.django_db
class TestNotificationTemplates:
    def test_success_default(self, monkeypatch, order):
        settings = configure(monkeypatch, on_finalization_success=pytest_config())

        notifs.publish_finalization_success(order)

        assert len(notifications) == 1
        body, title, notify_type = notifications[0]
        link = settings.url_root.rstrip("/") + reverse("order", args=[order.id])
        assert body == (
            f"Order <a href='{link}'>{order.name}</a> with domains "
            "acme.localhost, acme2.localhost finalized successfully"
        )
        assert title == notifs.DEFAULT_SUCCESS_TITLE
        assert "✅" in title
        assert notify_type == "success"

    def test_error_default(self, monkeypatch, order):
        configure(monkeypatch, on_finalization_error=pytest_config())

        notifs.publish_finalization_error(order)

        assert len(notifications) == 1
        body, title, notify_type = notifications[0]
        assert order.name in body
        assert "acme.localhost, acme2.localhost" in body
        assert body.endswith("had an error during finalization")
        assert "❌" in title
        assert notify_type == "failure"

    def test_custom_template(self, monkeypatch, order):
        configure(
            monkeypatch,
            on_finalization_success=pytest_config(
                template=(
                    "{{ order.name }} ({{ order.status }}) for "
                    "{{ order.account.name }}: "
                    "{% for i in order.identifiers.all %}[{{ i.value }}]{% endfor %}"
                ),
                title="Done {{ order.name }} & {{ domains|length }}",
            ),
        )

        notifs.publish_finalization_success(order)

        body, title, _ = notifications[0]
        assert body == (
            f"{order.name} ({order.status}) for {order.account.name}: "
            "[acme.localhost][acme2.localhost]"
        )
        # Titles aren't HTML-escaped
        assert title == f"Done {order.name} & 2"

    def test_values_are_escaped(self):
        assert notifs.render(
            "{{ domains|join:', ' }}", "", {"domains": ["<b>evil</b>"]}
        ) == ("&lt;b&gt;evil&lt;/b&gt;")

    def test_broken_template_falls_back_to_default(self, monkeypatch, order):
        configure(
            monkeypatch,
            on_finalization_success=pytest_config(template="{% if %}"),
        )

        notifs.publish_finalization_success(order)

        body, _, _ = notifications[0]
        assert body.endswith("finalized successfully")

    @pytest.mark.parametrize(
        "config", [None, NotificationEventConfig(enabled=False, services=["pytest://"])]
    )
    def test_inactive_sends_nothing(self, monkeypatch, order, config):
        configure(
            monkeypatch, on_finalization_success=config, on_finalization_error=config
        )

        notifs.publish_finalization_success(order)
        notifs.publish_finalization_error(order)

        assert notifications == []
