"""Springer Nature Open Access metadata. Credentials and results are independent."""
from .springer_nature import normalize, request_page

URL = "https://api.springernature.com/openaccess/json"


def page(client, profile, query, offset, size):
    return request_page(client, URL, profile, query, offset, size)
