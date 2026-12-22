"""Form renderer that builds ``<select>`` markup in Python instead of one template include per option.

Django's stock ``select.html`` includes ``select_option.html`` (which includes ``attrs.html``) for every
choice. Dropdowns listing assets, members or agreements therefore dominate the CPU time of form pages on a
fractional-CPU instance. The output here is identical to the stock templates; every other widget is rendered
by Django as before.
"""
from django.forms.renderers import DjangoTemplates
from django.utils.formats import localize
from django.utils.html import conditional_escape
from django.utils.safestring import SafeData, mark_safe
from django.utils.timezone import template_localtime

_SELECT = "django/forms/widgets/select.html"
_OPTION = "django/forms/widgets/select_option.html"


def _text(value) -> str:
    """What ``{{ value }}`` renders inside an autoescaping template."""
    return conditional_escape(localize(template_localtime(value)))


def _string(value) -> str:
    """What ``{{ value|stringformat:'s' }}`` renders."""
    formatted = str(value) if isinstance(value, tuple) else f"{value!s}"
    return _text(mark_safe(formatted) if isinstance(value, SafeData) else formatted)


def _attrs(attrs) -> str:
    out = []
    for name, value in attrs.items():
        if value is False:
            continue
        out.append(f" {_text(name)}" if value is True else f' {_text(name)}="{_string(value)}"')
    return "".join(out)


def _render_select(widget) -> str:
    out = [f'<select name="{_text(widget["name"])}"{_attrs(widget["attrs"])}>']
    for group_name, options, _index in widget["optgroups"]:
        if group_name:
            out.append(f'\n  <optgroup label="{_text(group_name)}">')
        for option in options:
            out.append(
                f'\n  <option value="{_string(option["value"])}"{_attrs(option["attrs"])}>'
                f'{_text(option["label"])}</option>\n'
            )
        if group_name:
            out.append("\n  </optgroup>")
    out.append("\n</select>")
    return "".join(out)


class FastSelectRenderer(DjangoTemplates):
    def render(self, template_name, context, request=None):
        if template_name == _SELECT:
            widget = context["widget"]
            if all(o["template_name"] == _OPTION for _g, options, _i in widget["optgroups"] for o in options):
                return mark_safe(_render_select(widget))
        return super().render(template_name, context, request=request)
