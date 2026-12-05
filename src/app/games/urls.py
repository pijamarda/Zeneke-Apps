from django.urls import path, register_converter

from . import views


class SlugConverter:
    """Lowercase letters, digits, dots and hyphens; never a leading dot."""
    regex = r'[a-z0-9][a-z0-9.-]*'

    def to_python(self, value):
        return value

    def to_url(self, value):
        return value


register_converter(SlugConverter, 'gslug')

app_name = 'games'

urlpatterns = [
    path('', views.index, name='index'),
    path('<gslug:game>/', views.game, name='game'),
    path('<gslug:game>/<gslug:vendor>/', views.vendor, name='vendor'),
    path('<gslug:game>/<gslug:vendor>/<gslug:model>/', views.result, name='result'),
    path('<gslug:game>/<gslug:vendor>/<gslug:model>/play/', views.play, name='play'),
    path('<gslug:game>/<gslug:vendor>/<gslug:model>/picture/', views.picture, name='picture'),
]
