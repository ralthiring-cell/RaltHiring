"""Standard pagination producing the HireHub envelope meta structure."""

from __future__ import annotations

from typing import Any

from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class StandardPageNumberPagination(PageNumberPagination):
    """Page-number pagination capped at max_page_size=100."""

    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_meta(self) -> dict[str, Any]:
        return {
            "page": self.page.number,
            "page_size": self.get_page_size(self.request),
            "total": self.page.paginator.count,
            "total_pages": self.page.paginator.num_pages,
            "next": self.get_next_link(),
            "previous": self.get_previous_link(),
        }

    def get_paginated_response(self, data: Any) -> Response:
        return Response(
            {
                "success": True,
                "data": data,
                "meta": self.get_meta(),
            }
        )
