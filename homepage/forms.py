"""Общие классы для форм проекта."""

from typing import Any

from django import forms


class BootstrapFormMixin:
    """Добавляет полям формы CSS-классы Bootstrap.

    Класс подставляется после создания формы, поэтому не нужно
    повторять `attrs={"class": ...}` в каждом виджете.
    """

    fields: dict[str, forms.Field]

    def apply_bootstrap(self) -> None:
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                css = "form-check-input"
            elif isinstance(widget, forms.Select):
                css = "form-select"
            else:
                css = "form-control"
            old = widget.attrs.get("class", "")
            widget.attrs["class"] = f"{old} {css}".strip()


class BootstrapForm(BootstrapFormMixin, forms.Form):
    """Обычная форма с оформлением Bootstrap."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.apply_bootstrap()


class BootstrapModelForm(BootstrapFormMixin, forms.ModelForm):
    """Форма модели с оформлением Bootstrap."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.apply_bootstrap()
