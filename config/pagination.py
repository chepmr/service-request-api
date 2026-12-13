from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """Page-number pagination shared by every list endpoint.

    Response shape: {"count", "next", "previous", "results"}.
    Clients choose a page with ?page=N and its size with ?page_size=N.
    """

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
