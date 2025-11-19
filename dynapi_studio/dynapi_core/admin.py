from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.urls import path, reverse
from django.template.response import TemplateResponse
from django.utils.translation import gettext_lazy as _
from django.shortcuts import redirect
from django.core.exceptions import PermissionDenied
from django.db.models import Q

from .models import User, Role, UserRole
from .db_introspection import DatabaseIntrospector
from .generation import get_dynamic_resources, EXCLUDED_TABLES
from .api_router import reload_dynamic_routes


# =========================
#  Inlines
# =========================
class UserRoleInline(admin.TabularInline):
    """
    Inline pour gérer les permissions par table (UserRole)
    directement depuis la fiche utilisateur.
    """
    model = UserRole
    extra = 0
    fields = (
        "table_name",
        "role",
        "can_create",
        "can_read",
        "can_update",
        "can_delete",
    )
    readonly_fields = ()
    verbose_name = "Permission de table"
    verbose_name_plural = "Permissions de tables"


# =========================
#  Admin User / Role / UserRole
# =========================
@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = DjangoUserAdmin.fieldsets + (
        (_("Informations supplémentaires"), {"fields": ("contact",)}),
    )
    list_display = ("username", "email", "contact", "is_staff", "is_active")
    search_fields = ("username", "email", "contact")
    inlines = [UserRoleInline]


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "description")
    search_fields = ("name",)


@admin.register(UserRole)
class UserRoleAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "table_name",
        "role",
        "can_create",
        "can_read",
        "can_update",
        "can_delete",
    )
    list_filter = ("table_name", "can_create", "can_read", "can_update", "can_delete")
    search_fields = ("user__username", "user__email", "table_name")
    autocomplete_fields = ("user", "role")
    ordering = ("table_name", "user__username")


# =========================
#  Vues d'admin DynAPI Studio
# =========================
def dynapi_overview(request):
    """
    Vue d'overview DynAPI-Studio dans l'admin Django.

    Affiche :
    - toutes les tables du schéma public
    - si elles sont exposées dynamiquement ou non
    - le nombre de règles UserRole associées
    - les URLs d'API dynamiques quand elles existent
    """
    introspector = DatabaseIntrospector()
    tables_info = introspector.get_all_tables_info()
    dynamic_resources = get_dynamic_resources()

    table_rows = []
    for table in tables_info:
        name = table.name
        if name in EXCLUDED_TABLES:
            is_internal = True
        else:
            is_internal = False

        is_exposed = name in dynamic_resources
        permissions_count = UserRole.objects.filter(table_name=name).count()
        api_url = f"/api/dyn/{name}/" if is_exposed else None

        table_rows.append(
            {
                "name": name,
                "columns_count": len(table.columns),
                "is_internal": is_internal,
                "is_exposed": is_exposed,
                "permissions_count": permissions_count,
                "api_url": api_url,
            }
        )

    # Tri : d'abord les tables métier, puis les internes
    table_rows.sort(key=lambda r: (r["is_internal"], r["name"]))

    context = dict(
        admin.site.each_context(request),
        title=_("DynAPI Studio – Vue d'ensemble"),
        dynapi_tables=table_rows,
    )

    return TemplateResponse(
        request,
        "admin/dynapi_core/dynapi_overview.html",
        context,
    )


def dynapi_permissions_view(request):
    """
    Interface simple de gestion des permissions par table / utilisateur.
    Utilise UserRole + quelques filtres de base.
    """
    q = request.GET.get("q", "")
    table = request.GET.get("table", "")
    user = request.GET.get("user", "")

    qs = UserRole.objects.select_related("user", "role").all()
    if table:
        qs = qs.filter(table_name__icontains=table)
    if user:
        qs = qs.filter(
            Q(user__username__icontains=user) | Q(user__email__icontains=user)
        )
    if q:
        qs = qs.filter(
            Q(user__username__icontains=q)
            | Q(user__email__icontains=q)
            | Q(table_name__icontains=q)
        )

    context = dict(
        admin.site.each_context(request),
        title=_("DynAPI – Permissions par table"),
        userroles=qs.order_by("table_name", "user__username")[:500],
        search=q,
        table_filter=table,
        user_filter=user,
    )
    return TemplateResponse(
        request,
        "admin/dynapi_core/dynapi_permissions.html",
        context,
    )


def dynapi_reload(request):
    """
    Action admin : recharger DynAPI (regénérer les modèles / viewsets dynamiques
    et ré-enregistrer les routes) puis revenir sur l'overview avec un message.
    """
    if not request.user.is_staff:
        raise PermissionDenied

    registered = reload_dynamic_routes()
    count = len(registered)

    messages.success(
        request,
        _("Routes dynamiques rechargées (%(count)d tables exposées).")
        % {"count": count},
    )

    # Redirection vers la page d'overview DynAPI
    url = reverse("admin:dynapi_overview")
    return redirect(url)


def get_dynapi_admin_urls(original_get_urls):
    """
    Injecte les routes DynAPI dans l'admin existant
    sans créer un AdminSite custom.
    """

    def wrapper():
        urls = original_get_urls()
        custom_urls = [
            path(
                "dynapi/overview/",
                admin.site.admin_view(dynapi_overview),
                name="dynapi_overview",
            ),
            path(
                "dynapi/permissions/",
                admin.site.admin_view(dynapi_permissions_view),
                name="dynapi_permissions",
            ),
            path(
                "dynapi/reload/",
                admin.site.admin_view(dynapi_reload),
                name="dynapi_reload",
            ),
        ]
        # On ajoute nos URLs custom AVANT les URLs standards
        return custom_urls + urls

    return wrapper


# On monkey-patch admin.site.get_urls pour ajouter nos vues DynAPI.
admin.site.get_urls = get_dynapi_admin_urls(admin.site.get_urls)
