"""Unified pagination utilities for FieldOps Nexus dashboards and multi-table views."""
from __future__ import annotations

from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator


class CachedPaginatorSummary:
    """Lightweight picklable paginator summary for read-cached views."""

    ELLIPSIS = Paginator.ELLIPSIS

    def __init__(self, count: int, per_page: int, num_pages: int):
        self.count = count
        self.per_page = per_page
        self.num_pages = num_pages

    @property
    def page_range(self):
        return range(1, self.num_pages + 1)

    def get_elided_page_range(self, number=1, *, on_each_side=3, on_ends=2):
        dummy = Paginator([], self.per_page)
        dummy.num_pages = self.num_pages
        return dummy.get_elided_page_range(number, on_each_side=on_each_side, on_ends=on_ends)


class CachedPageSummary:
    """Lightweight picklable page summary supporting pagination controls and optional item iteration."""

    def __init__(self, page_obj, *, include_items: bool = False):
        self.number = page_obj.number
        self._has_other = page_obj.has_other_pages()
        self._has_prev = page_obj.has_previous()
        self._prev_num = page_obj.previous_page_number() if self._has_prev else None
        self._has_next = page_obj.has_next()
        self._next_num = page_obj.next_page_number() if self._has_next else None
        self.object_list = list(page_obj) if include_items else []
        self.paginator = CachedPaginatorSummary(
            page_obj.paginator.count,
            page_obj.paginator.per_page,
            page_obj.paginator.num_pages,
        )

    def __iter__(self):
        return iter(self.object_list)

    def __len__(self) -> int:
        return len(self.object_list)

    def __bool__(self) -> bool:
        return bool(self.object_list)

    def has_other_pages(self) -> bool:
        return self._has_other

    def has_previous(self) -> bool:
        return self._has_prev

    def previous_page_number(self):
        return self._prev_num

    def has_next(self) -> bool:
        return self._has_next

    def next_page_number(self):
        return self._next_num


class KnownCountPaginator(Paginator):
    """Paginator subclass that reuses a precomputed total count to avoid a duplicate COUNT(*) query."""

    def __init__(self, object_list, per_page, *, total_count: int | None = None, **kwargs):
        super().__init__(object_list, per_page, **kwargs)
        if total_count is not None:
            self._known_count = int(total_count)

    @property
    def count(self):
        # A plain property shadows Paginator.count's cached_property, so the
        # computed total must be memoised here or every access re-runs COUNT(*).
        if not hasattr(self, "_known_count"):
            self._known_count = super().count
        return self._known_count


def paginate_dashboard_queryset(request, queryset, page_param: str = "page", per_page: int = 10, total_count: int | None = None):
    """Safely paginate any dashboard queryset or list.

    - Clamps invalid or negative page numbers to page 1.
    - Clamps page numbers beyond the max page to paginator.num_pages.
    - Generates a preserved query string omitting ``page_param`` so existing filters are kept in page links.
    """
    paginator = KnownCountPaginator(queryset, per_page, total_count=total_count)
    raw_page = request.GET.get(page_param, "1")

    try:
        page_num = int(raw_page)
        if page_num < 1:
            page_num = 1
    except (ValueError, TypeError):
        page_num = 1

    if paginator.num_pages > 0 and page_num > paginator.num_pages:
        page_num = paginator.num_pages

    try:
        page_obj = paginator.page(page_num)
    except (EmptyPage, PageNotAnInteger):
        page_obj = paginator.page(1)

    # Build preserved query string without the current page parameter
    query_dict = request.GET.copy()
    if page_param in query_dict:
        query_dict.pop(page_param)
    preserved_params = query_dict.urlencode()

    return page_obj, preserved_params
