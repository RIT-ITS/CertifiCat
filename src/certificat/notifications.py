import logging
import urllib.parse
from enum import Enum

import inject
from apprise import Apprise, NotifyFormat, NotifyType
from apprise.decorators import notify
from django.template import Context, Template
from django.urls import reverse

from certificat.modules.acme import models as db
from certificat.settings.dynamic import ApplicationSettings, NotificationEventConfig

logger = logging.getLogger(__name__)


DEFAULT_SUCCESS_TITLE = "✅ Order finalized"
DEFAULT_SUCCESS_TEMPLATE = (
    "Order <a href='{{ link_to_order }}'>{{ order.name }}</a> with domains "
    '{{ domains|join:", " }} finalized successfully'
)
DEFAULT_ERROR_TITLE = "❌ Order finalization failed"
DEFAULT_ERROR_TEMPLATE = (
    "Order <a href='{{ link_to_order }}'>{{ order.name }}</a> with domains "
    '{{ domains|join:", " }} had an error during finalization'
)

notify_type_levels = {
    NotifyType.FAILURE.value: logging.ERROR,
    NotifyType.WARNING.value: logging.WARNING,
}


@notify(on="stdout", name="Stdout Logger", body_format=NotifyFormat.TEXT)
def stdout_logger(body: str, title: str, notify_type: str, *args, **kwargs):
    log_level = notify_type_levels.get(str(notify_type).lower(), logging.INFO)
    logger.log(log_level, f"{title} - {body}")


class Events(Enum):
    FINALIZATION_SUCCESS = "finalization-success"
    FINALIZATION_ERROR = "finalization-error"


class AppriseWrapper:
    def __init__(self, config: NotificationEventConfig | None):
        self.config = config

    @property
    def active(self) -> bool:
        return bool(self.config and self.config.enabled)

    def notify(
        self,
        body: str | bytes,
        title: str | bytes = "",
        notify_type: NotifyType = NotifyType.INFO,
        *args,
        **kwargs,
    ) -> bool | None:
        if self.active:
            apprise = Apprise()
            for service in self.config.services:
                apprise.add(service)

            kwargs.setdefault("body_format", NotifyFormat.HTML)
            return apprise.notify(body, title, notify_type, *args, **kwargs)

        return True


def template_context(order: db.Order) -> dict:
    settings = inject.instance(ApplicationSettings)
    return {
        "order": order,
        "link_to_order": urllib.parse.urljoin(
            settings.url_root, reverse("order", args=[order.id])
        ),
        "domains": list(
            order.identifiers.order_by("value").values_list("value", flat=True)
        ),
    }


def render(
    template: str | None, default: str, context: dict, autoescape: bool = True
) -> str:
    """Render a notification template with the Django template language.

    A template that fails to render is logged and replaced by the default, so a
    configuration mistake doesn't swallow the notification.
    """
    context = Context(context, autoescape=autoescape)
    if template:
        try:
            return Template(template).render(context)
        except Exception:
            logger.exception("Notification template failed to render, using default")

    return Template(default).render(context)


def _publish(
    config: NotificationEventConfig | None,
    default_title: str,
    default_template: str,
    template_context: dict,
    notify_type: NotifyType,
):
    wrapper = AppriseWrapper(config)
    if not wrapper.active:
        return

    wrapper.notify(
        render(config.template, default_template, template_context),
        # Titles are plain text in most services, so don't HTML-escape them
        render(config.title, default_title, template_context, autoescape=False),
        notify_type,
    )


def publish_finalization_success(order: db.Order):
    settings = inject.instance(ApplicationSettings)
    logger.debug("Publishing on_finalization_success notification")

    _publish(
        settings.notifications.on_finalization_success,
        DEFAULT_SUCCESS_TITLE,
        DEFAULT_SUCCESS_TEMPLATE,
        template_context(order),
        NotifyType.SUCCESS,
    )


def publish_finalization_error(order: db.Order):
    settings = inject.instance(ApplicationSettings)
    logger.debug("Publishing on_finalization_error notification")

    _publish(
        settings.notifications.on_finalization_error,
        DEFAULT_ERROR_TITLE,
        DEFAULT_ERROR_TEMPLATE,
        template_context(order),
        NotifyType.FAILURE,
    )
