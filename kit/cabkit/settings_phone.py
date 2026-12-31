"""The same settings for the phone page.

web.py runs "settings.py ROTATE serve" and talks to it: one question a line, one answer a line, both JSON.
The questions: {"do": "list"}, {"do": "set", "page", "row", "at" or "text"} and {"do": "game", ...}, see GameFeatures.
"""
import json
import os
import re
import shutil
import sys

import show
import ui


def plain(words):
    """Words without the pictures of buttons."""
    return re.sub(r'\s+', ' ', re.sub(r'\{[^}]*\}', '', words or '')).strip()


def can_change(row):
    return hasattr(row.action, 'phone_form')


def describe(row):
    """A line for the page.

    k = its kind: 'choice', 'range', 'text', 'secret', 'cab' = only on the cabinet, 'look' = only to look at.
    """
    row = ui.Row(*row)
    form = row.action.phone_form() if can_change(row) else dict(k='cab' if row.action else 'look', o=[], at=-1)
    return dict(form, n=plain(row.name), v=plain(row.value), tip=plain(row.news))


class RecordedUi:
    """Stands in for the module ui: keeps the rows of a page instead of showing them."""

    def __init__(self):
        self.get_rows = self.get_extra = None

    def __getattr__(self, name):
        return getattr(ui, name)

    def page(self, keys, title, rows, extra=None):
        self.get_rows, self.get_extra = rows, extra

    def rows(self):
        return [ui.Row(*row) for row in self.get_rows()]

    def save(self):
        """The third button. It is only there if something has changed. Returns whether it was."""
        extra = self.get_extra()
        if extra:
            extra[1](None)
        return bool(extra)


class GameFeatures:
    """The features of one game (gameset.py).

    The questions: path = the game, what = 'setup' (the lines, or a change if there are row and at), 'default' (keep it
    like this) or 'standard' (back to what the emulator does by itself).
    """

    def __init__(self):
        self.path = None
        self.page = None
        self.nothing = False            # there is nothing to set for this game

    def open(self, path):
        import gameset  # only when it's needed: the settings start faster without it

        self.path = None                # until it has worked
        self.page = RecordedUi()
        self.nothing = isinstance(gameset.page(self.page, None, path), str)
        self.path = path

    def answer(self, question):
        if self.path != question['path'] or question['what'] == 'setup' and 'row' not in question:
            self.open(question['path'])
        if self.nothing:
            return dict(ok=True, rows=[], note='')
        note = self._change(question)
        rows = self.page.rows()
        lines = [dict(describe(row), i=number) for number, row in enumerate(rows) if can_change(row)]
        return dict(ok=True, note=note, rows=lines, plain=rows[-1].action is None)

    def _change(self, question):
        if question['what'] == 'default':
            return 'Saved. It always starts like this now.' if self.page.save() else 'Saved.'
        if question['what'] == 'standard':
            back = self.page.rows()[-1].action
            if back:
                back(None)
            self.page.save()
            return 'Back to the standard.'
        if 'row' in question:
            self.page.rows()[int(question['row'])].action.phone_answer(question)
            self.page.save()            # on the page every change counts right away
            return 'Saved'
        return ''


class Pages:
    """The pages of the settings: [(name, rows), ...]"""

    def __init__(self, pages, version):
        self.pages = pages
        self.version = version

    def answer(self, question):
        news = self._change(question) if question.get('do') == 'set' else None
        return dict(ok=True, note=plain(news) if isinstance(news, str) else '',
                    pages=[dict(n=name, rows=[describe(row) for row in rows()]) for name, rows in self.pages],
                    version=self.version, free=round(shutil.disk_usage('/').free / 1e9))

    def _change(self, question):
        rows = dict(self.pages)[question['page']]()
        row = next(row for row in rows if plain(row.name) == question['row'])
        if not can_change(row):
            raise ValueError('only on the cabinet')
        return row.action.phone_answer(question)


def _show_nothing(*_, **__):
    """The settings run beside whatever is on the screen."""


def serve(pages, version):
    """Answers questions until the phone page goes away."""
    answers = os.fdopen(os.dup(1), 'w', 1)
    os.dup2(2, 1)                       # whatever else is printed must not come between the answers
    show.push = show.draw = _show_nothing
    settings, features = Pages(pages, version), GameFeatures()
    for line in sys.stdin:
        try:
            question = json.loads(line)
            answer = (features if question.get('do') == 'game' else settings).answer(question)
            text = json.dumps(answer)
        except Exception as error:      # one question that goes wrong must not end the program
            print('page settings:', repr(error), file=sys.stderr)
            text = json.dumps(dict(ok=False, note='That did not work.'))
        answers.write(text + '\n')
