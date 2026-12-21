import django_filters
from crispy_forms.helper import FormHelper
from crispy_forms.layout import Column, Layout, Row, Submit
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy


class ColleagueFilter(django_filters.FilterSet):
    status = django_filters.ChoiceFilter(
        method="filter_status",
        label=gettext_lazy("Status"),
        empty_label=None,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        users = self.queryset
        self.filters["status"].extra["choices"] = [
            ("all", _("All (%(count)s)") % {"count": users.count()}),
            ("active", _("Active (%(count)s)") % {"count": users.active().count()}),
            (
                "offboarded",
                _("Offboarded (%(count)s)") % {"count": users.offboarded().count()},
            ),
        ]
        self.form.helper = FormHelper()
        self.form.helper.form_method = "get"
        self.form.helper.layout = Layout(
            Row(
                Column("status", css_class="col-md-3"),
                Column(
                    Submit("submit", _("Apply"), css_class="btn btn-primary"),
                    css_class="col-md-2 mt-5 d-flex align-items-start",
                ),
                css_class="g-2",
            )
        )

    def filter_status(self, queryset, name, value):
        return queryset.filter_by_status(value)
