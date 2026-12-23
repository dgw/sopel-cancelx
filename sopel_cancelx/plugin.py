"""sopel-cancelx

A Sopel plugin to cancel X links
"""
from __future__ import annotations

import random
import re
from typing import TYPE_CHECKING
from urllib.parse import urlparse, urlunparse

from sopel import config, plugin
from sopel.config import types

from .util import get_healthy_instances

if TYPE_CHECKING:
    from sopel import bot, trigger


DOMAIN_REGEX = r"(?P<url>https?://(?:(?:www|m(?:obile)?)\.)?(?:twitter|x)\.com/\S+)"
OUTPUT_PREFIX = '[X Cancelled] '
DEFAULT_REPLACEMENT_DOMAIN = "twiiit.com"
DEFAULT_ALTERNATE_DOMAINS = [
    "vxtwitter.com",
    "fixvx.com",
    "nitter.net",
]


class CancelXSection(types.StaticSection):
    alternate_domains = types.ListAttribute(
        "alternate_domains",
        default=DEFAULT_ALTERNATE_DOMAINS,
    )
    replacement_domain = types.ValidatedAttribute(
        "replacement_domain",
        default=DEFAULT_REPLACEMENT_DOMAIN,
    )


def setup(bot):
    bot.settings.define_section("cancelx", CancelXSection)
    bot.memory['cancelx_instance_cache'] = None
    if stored_list := bot.db.get_plugin_value('cancelx', 'instance_cache'):
        bot.memory['cancelx_instance_cache'] = stored_list
    try:
        update_instance_cache(bot)
    except Exception:
        # Ignore any fetch error during setup and let the plugin finish loading;
        # the interval job will retry later.
        pass

def shutdown(bot):
    if 'cancelx_instance_cache' in bot.memory:
        if bot.memory['cancelx_instance_cache'] is not None:
            bot.db.set_plugin_value(
                'cancelx',
                'instance_cache',
                bot.memory['cancelx_instance_cache'],
            )
        del bot.memory['cancelx_instance_cache']


def configure(settings):
    settings.define_section("cancelx", CancelXSection)
    settings.cancelx.configure_setting(
        'alternate_domains',
        'List of alternate X/Twitter domains to cancel (one per line).',
    )
    settings.cancelx.configure_setting(
        'replacement_domain',
        'The domain to use for cancelled X/Twitter links. '
        'Enter "auto" to choose a random known healthy instance automatically.',
    )


@plugin.interval(905)
def update_instance_cache(bot: bot.Sopel):
    replacement_domain = bot.settings.cancelx.replacement_domain
    if replacement_domain and replacement_domain != 'auto':
        # skip fetch if the bot owner configured a specific replacement domain
        return

    healthy_instances = get_healthy_instances()
    if healthy_instances:
        bot.memory['cancelx_instance_cache'] = healthy_instances
    else:
        # Might want to log an empty list, since it's probably an error
        # contacting the status API. But for now, just don't overwrite the cache
        # if the list is empty.
        pass


def _twitter_alt_domains():
    """Build a url_lazy loader for the specified callback type.

    :param str path_regex: The path to be appended to each domain regex
    :return: A loader to be called by url_lazy()
    :rtype: Callable[[Config], List[re.Pattern]]
    """
    def loader(settings: config.Config):
        """Lazy loader for configured alt domains

        :param settings: bot.config
        :type settings: :class:`~sopel.config.Config`
        :return: A list of compiled regexes
        :rtype: List[re.Pattern]
        """
        # Use a set to mitigate duplicate entries
        patterns = set()
        for domain in settings.cancelx.alternate_domains:
            patterns.add(r"(?P<url>https?://{}/\S+)".format(re.escape(domain)))

        return [
            re.compile(pattern) for pattern in patterns
            if f'//{re.escape(settings.cancelx.replacement_domain)}/' not in pattern
        ]

    return loader


def _cancel_x_link(url: str, replacement_domain: str = DEFAULT_REPLACEMENT_DOMAIN) -> str:
    """Cancel a ``url`` (modify it to use ``replacement_domain``).

    Returns empty string if the URL is already cancelled.
    """
    parsed = urlparse(url)
    if parsed.hostname == replacement_domain:
        return ''  # Already cancelled

    if parsed.port:
        replacement_domain += f":{parsed.port}"
    return urlunparse(parsed._replace(scheme='https', netloc=replacement_domain))


@plugin.url_lazy(_twitter_alt_domains())
@plugin.url(DOMAIN_REGEX)
@plugin.output_prefix(OUTPUT_PREFIX)
@plugin.echo  # sometimes reddit, HN, etc. submissions the bot expands are X links
def cancel_x_links(bot: bot.Sopel, trigger: trigger.Trigger):
    replacement_domain = bot.settings.cancelx.replacement_domain
    if not replacement_domain or replacement_domain == 'auto':
        try:
            replacement_domain = random.choice(bot.memory['cancelx_instance_cache'])
        except (TypeError, IndexError):
            # instance cache is empty or unpopulated; use default domain
            replacement_domain = DEFAULT_REPLACEMENT_DOMAIN

    if canceled_link := _cancel_x_link(trigger.group(1), replacement_domain):
        bot.say(canceled_link)
