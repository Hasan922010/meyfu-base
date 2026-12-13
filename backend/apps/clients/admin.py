from decimal import Decimal

from django import forms
from django.contrib import admin
from django.db import transaction

from apps.core.admin import AppendOnlyAdmin
from apps.sales.services.debt import adjust_client_debt

from .models import Client, ClientVisit, Route


class ClientAdminForm(forms.ModelForm):
    def clean_current_debt(self):
        value = self.cleaned_data.get("current_debt")
        if value is not None and value < Decimal("0"):
            raise forms.ValidationError("Joriy qarz manfiy bo'lishi mumkin emas.")
        return value


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ("name", "distributor", "days_of_week", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "distributor__full_name")
    autocomplete_fields = ("distributor",)


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    form = ClientAdminForm
    list_display = (
        "name", "owner_name", "phone", "route", "client_type",
        "current_debt", "debt_limit", "is_blocked",
    )
    list_editable = ("current_debt",)
    list_filter = ("client_type", "is_blocked", "route")
    search_fields = ("name", "owner_name", "phone", "phone2", "inn")
    autocomplete_fields = ("route",)

    def save_model(self, request, obj, form, change):
        target_debt = obj.current_debt or Decimal("0")
        debt_changed = "current_debt" in form.changed_data

        if change:
            db_debt = (
                Client.objects.filter(pk=obj.pk)
                .values_list("current_debt", flat=True)
                .first()
                or Decimal("0")
            )
            # Boshqa maydonlarni saqlaganda parallel sotuv/to'lovdan kelgan qarz ustiga yozilmasin
            obj.current_debt = db_debt
            with transaction.atomic():
                super().save_model(request, obj, form, change)
                if debt_changed:
                    adjust_client_debt(
                        client=obj, target_debt=target_debt, user=request.user
                    )
            return

        obj.current_debt = Decimal("0")
        with transaction.atomic():
            super().save_model(request, obj, form, change)
            if target_debt > Decimal("0"):
                adjust_client_debt(
                    client=obj, target_debt=target_debt, user=request.user
                )


@admin.register(ClientVisit)
class ClientVisitAdmin(AppendOnlyAdmin):
    list_display = (
        "checked_in_at", "client", "distributor", "result",
        "latitude", "longitude",
    )
    list_filter = ("result",)
    search_fields = ("client__name", "distributor__full_name")
    date_hierarchy = "checked_in_at"
