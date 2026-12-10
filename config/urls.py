from django.contrib import admin
from django.urls import path

from vendas import views

admin.site.site_header = "Administração da Bilheteria"
admin.site.site_title = "Bilheteria"

urlpatterns = [
    path("", views.catalogo, name="catalogo"),
    path("eventos/<int:evento_id>/comprar/", views.comprar, name="comprar"),
    path("compras/<uuid:codigo>/", views.acompanhar, name="acompanhar"),
    path("compras/<uuid:codigo>/estado/", views.estado, name="estado"),
    path("painel/", views.painel, name="painel"),
    path("painel/dados/", views.dados_painel, name="dados_painel"),
    path("painel/simular/", views.simular, name="simular"),
    path("admin/", admin.site.urls),
]
