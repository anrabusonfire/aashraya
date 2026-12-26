from django.contrib import admin
from django.urls import path
from drf_spectacular.views import SpectacularAPIView
from core import api
from scraper.views import archive_download
urlpatterns=[
    path('admin/scraper-archive/<str:sha256>/',archive_download,name='scraper_archive'),
    path('admin/',admin.site.urls),
    path('api/v1/health/',api.Health.as_view()),
    path('api/v1/public/catalogue/',api.PublicCatalogue.as_view()),
    path('api/v1/auth/csrf/',api.Csrf.as_view()),
    path('api/v1/auth/signup/',api.Auth.as_view(),{'action':'signup'}),
    path('api/v1/auth/login/',api.Auth.as_view(),{'action':'login'}),
    path('api/v1/auth/logout/',api.Logout.as_view()),
    path('api/v1/auth/me/',api.Me.as_view()),
    path('api/v1/account/',api.Account.as_view()),
    path('api/v1/profile/',api.ProfileView.as_view()),
    path('api/v1/profile/complete/',api.Complete.as_view()),
    path('api/v1/profile/preferences/',api.Preferences.as_view()),
    path('api/v1/reference/',api.Reference.as_view()),
    path('api/v1/reference/birth-calendar/',api.BirthCalendar.as_view()),
    path('api/v1/schemes/',api.Catalogue.as_view()),
    path('api/v1/schemes/recommended/',api.Catalogue.as_view(),{'recommended':True}),
    path('api/v1/schemes/<uuid:pk>/',api.Detail.as_view()),
    path('api/v1/saved/',api.Catalogue.as_view(),{'saved_only':True}),
    path('api/v1/bookmarks/<uuid:pk>/',api.Save.as_view()),
    path('api/v1/eligibility/',api.EligibilityView.as_view()),
]
