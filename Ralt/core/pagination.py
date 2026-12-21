"""Standard DRF pagination wrapping results in the unified success envelope."""
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class StandardResultsSetPagination(PageNumberPagination):
    """Paginates responses with page & page_size query params and standardized envelope."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response(
            {
                "success": True,
                "message": "Fetched successfully.",
                "data": {
                    "results": data,
                    "pagination": {
                        "count": self.page.paginator.count,
                        "total_pages": self.page.paginator.num_pages,
                        "current_page": self.page.number,
                        "page_size": self.get_page_size(self.request),
                        "next": self.get_next_link(),
                        "previous": self.get_previous_link(),
                    },
                },
            }
        )

    def get_paginated_response_schema(self, schema):
        return {
            "type": "object",
            "required": ["success", "message", "data"],
            "properties": {
                "success": {"type": "boolean", "example": True},
                "message": {"type": "string", "example": "Fetched successfully."},
                "data": {
                    "type": "object",
                    "properties": {
                        "results": schema,
                        "pagination": {
                            "type": "object",
                            "properties": {
                                "count": {"type": "integer", "example": 200},
                                "total_pages": {"type": "integer", "example": 10},
                                "current_page": {"type": "integer", "example": 1},
                                "page_size": {"type": "integer", "example": 20},
                                "next": {"type": "string", "nullable": True},
                                "previous": {"type": "string", "nullable": True},
                            },
                        },
                    },
                },
            },
        }
