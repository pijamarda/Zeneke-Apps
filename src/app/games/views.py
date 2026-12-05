from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.clickjacking import xframe_options_sameorigin

from . import library

# Sandbox for model-written games: scripts run, but in an opaque origin (no
# cookies, storage or session), with no network and no external resources.
# Keep in step with the iframe's sandbox attribute in templates/games/result.html.
GAME_SANDBOX = 'allow-scripts allow-pointer-lock'
GAME_CSP = '; '.join([
    f'sandbox {GAME_SANDBOX}',
    "default-src 'none'",
    "script-src 'unsafe-inline'",
    "style-src 'unsafe-inline'",
    'img-src data: blob:',
    'media-src data: blob:',
    'font-src data:',
    "connect-src 'none'",
    "frame-ancestors 'self'",
])


def _game_or_404(slug):
    game = library.get_game(slug)
    if game is None:
        raise Http404('No such game')
    return game


def _result_or_404(game_slug, vendor, model):
    game = _game_or_404(game_slug)
    result = game.result(vendor, model)
    if result is None:
        raise Http404('No such result')
    return game, result


def _crumbs(game=None, vendor=None):
    crumbs = [('Juegos', reverse('games:index'))]
    if game:
        crumbs.append((game.name, reverse('games:game', args=[game.slug])))
    if vendor:
        crumbs.append((vendor.name, reverse('games:vendor', args=[game.slug, vendor.slug])))
    return crumbs


def index(request):
    return render(request, 'games/index.html', {'games': library.list_games()})


def game(request, game):
    game = _game_or_404(game)
    return render(request, 'games/game.html', {
        'game': game,
        'groups': game.vendors(),
        'crumbs': _crumbs(),
    })


def vendor(request, game, vendor):
    game = _game_or_404(game)
    group = game.vendor(vendor)
    if group is None:
        raise Http404('No results from this vendor')
    return render(request, 'games/vendor.html', {
        'game': game,
        'group': group,
        'crumbs': _crumbs(game),
    })


def result(request, game, vendor, model):
    game, result = _result_or_404(game, vendor, model)
    return render(request, 'games/result.html', {
        'game': game,
        'result': result,
        'sandbox': GAME_SANDBOX,
        'crumbs': _crumbs(game, game.vendor(result.vendor)),
    })


@xframe_options_sameorigin
def play(request, game, vendor, model):
    _, result = _result_or_404(game, vendor, model)
    if not result.has_game:
        raise Http404('This run produced no game')
    try:
        content = result.game_file.read_bytes()
    except OSError:
        raise Http404('Game file unreadable')
    response = HttpResponse(content, content_type='text/html; charset=utf-8')
    response['Content-Security-Policy'] = GAME_CSP
    response['Cache-Control'] = 'public, max-age=300'
    return response


def picture(request, game, vendor, model):
    _, result = _result_or_404(game, vendor, model)
    if result.picture_file is None:
        raise Http404('No picture for this result')
    try:
        handle = result.picture_file.open('rb')
    except OSError:
        raise Http404('Picture unreadable')
    response = FileResponse(handle, content_type='image/png')
    response['Cache-Control'] = 'public, max-age=3600'
    return response
