"""sopel-cancelx utility functions."""
from __future__ import annotations

from urllib.parse import urlsplit

import requests


def get_healthy_instances():
	"""Return the base URLs of healthy instances from the status API."""
	response = requests.get("https://status.d420.de/api/v1/instances", timeout=10)
	response.raise_for_status()
	instances = response.json()
	if isinstance(instances, dict):
		instances = instances["hosts"]

	urls = []
	for instance in instances:
		if instance.get("healthy") is not True:
			continue
		url = urlsplit(instance["url"])
		if url.netloc:
			urls.append(url.netloc)
	return urls
