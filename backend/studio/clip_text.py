"""Preview and apply shared text edits on a completed render."""

import hashlib
import json

from .forms import ClipTextForm


def edit_value(value, change, separator):
    action, text = change["action"], change["text"]
    if action == "prepend":
        return separator.join(filter(None, (text, value)))
    if action == "append":
        return separator.join(filter(None, (value, text)))
    if action == "find":
        return value.replace(change["find"], text)
    return text


def clip_text_changes(job, data):
    """Build an immutable preview and tie its revision to the selected text and actions."""
    operations = {field: data[field] for field in ("title", "description") if data.get(field)}
    original = [
        (index, job.clips[index].get("name"), {field: job.clips[index].get(field) or "" for field in operations}
         | ({"youtube": job.clips[index].get("youtube") or {}} if data.get("youtube") else {}))
        for index in data["indices"]
    ]
    metadata = data.get("youtube")
    context = [str(job.pk), operations, original]
    if metadata:
        context.append(metadata)
    revision = hashlib.sha256(json.dumps(context, sort_keys=True).encode()).hexdigest()
    if data["revision"] and data["revision"] != revision:
        return revision, []

    changes = []
    for index, _, before in original:
        clip = job.clips[index]
        proposed = {
            field: edit_value(before[field], change, " " if field == "title" else "\n\n")
            for field, change in operations.items()
        }
        if metadata:
            previous = before["youtube"]
            proposed["youtube"] = {**previous, **metadata, "tags": [*previous.get("tags", []), *metadata.get("tags", [])]}
        touched = {field: value for field, value in proposed.items() if value != before[field]}
        if not touched:
            continue
        form = ClipTextForm(touched, only=touched)
        if not form.is_valid():
            field, errors = next(iter(form.errors.items()))
            raise ValueError(f"Clip {index + 1} {field}. {errors[0]}")
        after = {field: value for field, value in form.cleaned_data.items() if value != before[field]}
        if after:
            changes.append({"index": index, "title": clip.get("title") or f"Clip {index + 1}",
                            "before": {field: before[field] for field in after}, "after": after})

    return revision, changes
