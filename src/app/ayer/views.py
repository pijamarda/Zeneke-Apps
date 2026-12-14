from django.http import FileResponse, Http404
from django.shortcuts import render
from django.urls import reverse

from . import library


def _edition_or_404(year, month, day):
    edition = library.get_edition(year, month, day)
    if edition is None:
        raise Http404('No edition for this date')
    return edition


def _crumbs(year=None, month=None):
    crumbs = [('Ayer', reverse('ayer:index'))]
    if year is not None:
        crumbs.append((year, reverse('ayer:year', args=[year])))
    if year is not None and month is not None:
        month_num = int(month)
        crumbs.append((library.month_name(month_num), reverse('ayer:month', args=[year, month])))
    return crumbs


def index(request):
    editions = library.list_editions()
    latest = editions[0] if editions else None
    return render(request, 'ayer/index.html', {
        'latest': latest,
        'editions': editions,
        'year_groups': library.group_by_year_month(editions),
    })


def year_archive(request, year):
    editions = library.editions_for_year(year)
    if not editions:
        raise Http404('No editions for this year')
    year_group = library.group_by_year_month(editions)[0]
    return render(request, 'ayer/year.html', {
        'year': year,
        'year_group': year_group,
        'crumbs': _crumbs(),
    })


def month_archive(request, year, month):
    editions = library.editions_for_month(year, month)
    if not editions:
        raise Http404('No editions for this month')
    month_num = int(month)
    return render(request, 'ayer/month.html', {
        'year': year,
        'month': month,
        'month_name': library.month_name(month_num),
        'editions': editions,
        'crumbs': _crumbs(year),
    })


def edition(request, year, month, day):
    item = _edition_or_404(year, month, day)
    prev_edition, next_edition = library.adjacent_editions(item.date)
    return render(request, 'ayer/edition.html', {
        'edition': item,
        'prev_edition': prev_edition,
        'next_edition': next_edition,
        'crumbs': _crumbs(item.year_str, item.month_str),
    })


def image(request, year, month, day):
    item = _edition_or_404(year, month, day)
    try:
        handle = item.image_file.open('rb')
    except OSError:
        raise Http404('Edition image unreadable')
    response = FileResponse(handle, content_type=item.image_content_type)
    response['Cache-Control'] = 'public, max-age=86400'
    return response
