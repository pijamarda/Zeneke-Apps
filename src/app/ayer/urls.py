from django.urls import path, register_converter

from . import views


class FourDigitYearConverter:
    regex = r'\d{4}'

    def to_python(self, value):
        return value

    def to_url(self, value):
        return value


class TwoDigitConverter:
    regex = r'\d{2}'

    def to_python(self, value):
        return value

    def to_url(self, value):
        return value


register_converter(FourDigitYearConverter, 'ayeryear')
register_converter(TwoDigitConverter, 'ayertwo')

app_name = 'ayer'

urlpatterns = [
    path('', views.index, name='index'),
    path('<ayeryear:year>/', views.year_archive, name='year'),
    path('<ayeryear:year>/<ayertwo:month>/', views.month_archive, name='month'),
    path('<ayeryear:year>/<ayertwo:month>/<ayertwo:day>/', views.edition, name='edition'),
    path('<ayeryear:year>/<ayertwo:month>/<ayertwo:day>/image/', views.image, name='image'),
]
