# Notifications

<!-- md:config `certificat.notifications` -->

CertifiCat can send notifications about various events through [Apprise](https://github.com/caronc/apprise), which supports email, Slack, Microsoft Teams, webhooks, and many other services.

!!! note "Beta"
    Notifications are in beta. Message content may change.

## Events

| Event | Sent when | Default title | Default message |
|---|---|---|---|
| <!-- md:nowrap_key `on_finalization_success` --> | A finalizer returns a certificate. | `✅ Order finalized` | `Order <a href='{{ link_to_order }}'>{{ order.name }}</a> with domains {{ domains|join:", " }} finalized successfully` |
| <!-- md:nowrap_key `on_finalization_error` --> | Finalization fails and the order is marked `invalid`. | `❌ Order finalization failed` | `Order <a href='{{ link_to_order }}'>{{ order.name }}</a> with domains {{ domains|join:", " }} had an error during finalization` |

Success notifications are sent with the Apprise `success` type and error notifications with the `failure` type. Services that support it, such as Microsoft Teams, Slack and Discord, show these with a green or red accent and icon.

## Configuration

Each event takes a list of [Apprise URLs](https://github.com/caronc/apprise/wiki#notification-services):

``` yaml
certificat:
  notifications:
    on_finalization_success:
      services:
        - "mailtos://user:password@smtp.acme.edu?to=pki-team@acme.edu"
    on_finalization_error:
      enabled: true
      services:
        - "mailtos://user:password@smtp.acme.edu?to=pki-team@acme.edu"
        - "msteams://<token_a>/<token_b>/<token_c>/"
```

| Option | Default | Description |
|---|---|---|
| `enabled` | `true` | Send notifications for this event. |
| `services` | `[]` | Apprise URLs to notify. |
| `template` | Event default | HTML message body. See [Message templates](#message-templates). |
| `title` | Event default | Message title. Same context as `template`, without HTML escaping. |

## Message templates

The `template` and `title` options replace an event's default message and title. They are written in the [Django template language](https://docs.djangoproject.com/en/stable/ref/templates/language/), with this context:

| Variable | Value |
|---|---|
| `order` | The order, e.g. `{{ order.name }}`, `{{ order.status }}`, `{{ order.account.name }}`, `{{ order.identifiers.all }}`. |
| `link_to_order` | Absolute URL of the order's page in the web UI, built from `url_root`. |
| `domains` | The order's identifier values as a sorted list, e.g. `{{ domains|join:", " }}`. |

``` yaml
certificat:
  notifications:
    on_finalization_success:
      title: "Certificate issued for {{ domains|first }}"
      template: |
        <a href='{{ link_to_order }}'>{{ order.name }}</a> is ready to download.
        <ul>{% for domain in domains %}<li>{{ domain }}</li>{% endfor %}</ul>
      services:
        - "msteams://<token_a>/<token_b>/<token_c>/"
```

The message is sent as HTML and values in `template` are HTML-escaped. Apprise converts the HTML to text or Markdown for services that don't support HTML. `title` is not escaped. If a template fails to render, the error is logged and the event's default is sent instead.

## Testing a service URL

CertifiCat has included a custom `stdout://` notification handler. Configure this logger as a service URI to test logging.

``` yaml
certificat:
  notifications:
    on_finalization_success:
      services:
        - "stdout://"
```
