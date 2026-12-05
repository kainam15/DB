import uuid

from scripts.provision import demo_password
from smoke import call


def login(username, password=None):
    return call("/login", "POST", {"username": username, "password": password or demo_password()})


def unique_tag():
    return uuid.uuid4().hex[:8]
