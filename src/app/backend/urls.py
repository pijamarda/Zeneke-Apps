from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('allauth.urls')),
    path('bingo/', include('bingo.urls')),
    path('fercoins/', include('fercoins.urls')),
    path('games/', include('games.urls')),
    path('ayer/', include('ayer.urls')),
    path('', include('core.urls')),
]
