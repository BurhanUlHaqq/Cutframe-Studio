"""YouTube metadata shared by clip editors, exports and publishing."""

import re

from django import forms


GAMING_CATEGORY = "20"
DEFAULT_CATEGORY = "22"
CATEGORIES = [(DEFAULT_CATEGORY, "People & Blogs"), (GAMING_CATEGORY, "Gaming")]


def upload_tags(details):
    tags = details.get("tags", [])
    game = details.get("game_title") if details.get("category_id") == GAMING_CATEGORY else ""
    if game and all(tag.casefold() != game.casefold() for tag in tags):
        return [*tags, game]
    return tags


class TagsField(forms.Field):
    def to_python(self, value):
        if value is None:
            return []
        if isinstance(value, str):
            value = re.split(r"[,\r\n]", value)
        if not isinstance(value, list) or any(not isinstance(tag, str) for tag in value):
            raise forms.ValidationError("Enter video tags separated by commas or new lines.")
        tags = {}
        for raw_tag in value:
            tag = " ".join(raw_tag.split())
            if not tag:
                continue
            if len(tag) > 100 or (len(tag) == 1 and ord(tag) <= 255):
                raise forms.ValidationError("Use 2 to 100 characters per video tag, or one non-Latin character.")
            tags.setdefault(tag.casefold(), tag)
        return list(tags.values())


class YouTubeDetailsForm(forms.Form):
    category_id = forms.ChoiceField(choices=CATEGORIES, required=False)
    game_title = forms.CharField(max_length=100, required=False)
    tags = TagsField(required=False)
    pinned_comment = forms.CharField(max_length=2000, required=False)

    def clean(self):
        data = super().clean()
        data["category_id"] = data.get("category_id") or DEFAULT_CATEGORY
        if data["category_id"] != GAMING_CATEGORY:
            data["game_title"] = ""
        elif "game_title" in data:
            game = " ".join(data["game_title"].split())
            if len(game) == 1 and ord(game) <= 255:
                self.add_error("game_title", "Enter a game title that YouTube can also use as a video tag.")
            else:
                data["game_title"] = game
        tags = upload_tags(data)
        # YouTube counts the commas between tags and the quotes around multiword tags.
        length = sum(len(tag) + 2 * (" " in tag) for tag in tags) + max(0, len(tags) - 1)
        if length > 500:
            self.add_error("tags", "Keep YouTube video tags within 500 characters, including the game title, separators and quotes.")
        return data


class YouTubeDetailsField(forms.Field):
    def __init__(self, *, partial=False, **kwargs):
        super().__init__(**kwargs)
        self.partial = partial

    def to_python(self, value):
        if value is None:
            return None
        if not isinstance(value, dict):
            raise forms.ValidationError("Enter the YouTube details as an object.")
        form = YouTubeDetailsForm(value)
        if not form.is_valid():
            raise forms.ValidationError(next(iter(form.errors.values()))[0])
        if self.partial:
            return {field: item for field, item in form.cleaned_data.items() if item and value.get(field)}
        return form.cleaned_data
