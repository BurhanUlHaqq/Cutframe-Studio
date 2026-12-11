"""Manage reusable clip metadata in the current workspace."""

from django import forms
from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from .forms import ClipTextForm
from .models import MetadataDraft
from .views import ensure_owner, form_data
from .youtube_metadata import GAMING_CATEGORY, YouTubeDetailsForm


class MetadataDraftForm(forms.Form):
    field = forms.ChoiceField(choices=MetadataDraft.Field.choices)
    name = forms.CharField(max_length=80)
    value = forms.CharField(max_length=2000)

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    def clean(self):
        data = super().clean()
        field, value = data.get("field"), data.get("value")
        if field is None or value is None:
            return data
        if field in (MetadataDraft.Field.TITLE, MetadataDraft.Field.DESCRIPTION):
            form = ClipTextForm({field: value}, only=(field,))
        else:
            options = {field: value}
            if field == MetadataDraft.Field.GAME:
                options["category_id"] = GAMING_CATEGORY
            form = YouTubeDetailsForm(options)
        if not form.is_valid():
            self.add_error("value", next(iter(form.errors.values()))[0])
        else:
            value = form.cleaned_data[field]
            if not value:
                self.add_error("value", "Enter a value to save in this draft.")
            else:
                data["value"] = "\n".join(value) if field == MetadataDraft.Field.TAGS else value
        return data


def serialize(draft):
    return {"id": draft.pk, "field": draft.field, "name": draft.name, "value": draft.value}


def workspace_drafts(request):
    owner = request.session.get("studio_owner")
    return MetadataDraft.objects.filter(owner=owner) if owner else MetadataDraft.objects.none()


def save_draft(request, current=None):
    data, error = form_data(request, MetadataDraftForm)
    if error is not None:
        return error
    try:
        with transaction.atomic():
            if current is None:
                draft = MetadataDraft.objects.create(owner=ensure_owner(request), **data)
                return JsonResponse(serialize(draft), status=201)
            if not workspace_drafts(request).filter(pk=current.pk).update(**data):
                raise Http404
    except IntegrityError:
        return JsonResponse({"error": "A draft with that name already exists for this field."}, status=409)
    return JsonResponse({"id": current.pk, **data})


@require_http_methods(["GET", "POST"])
@never_cache
def drafts(request):
    if request.method == "POST":
        return save_draft(request)
    return JsonResponse({"drafts": [serialize(draft) for draft in workspace_drafts(request)]})


@require_POST
@never_cache
def edit(request, draft_id):
    return save_draft(request, get_object_or_404(workspace_drafts(request), pk=draft_id))


@require_POST
@never_cache
def delete(request, draft_id):
    draft = get_object_or_404(workspace_drafts(request), pk=draft_id)
    draft.delete()
    return JsonResponse({"deleted": True})
