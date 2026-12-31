"""Whole programs on a made-up cabinet."""
import json
import re
import unittest
import xml.etree.ElementTree as ElementTree

from cabinet import Cabinet

GAMES = {
    'alpha': ['Alpha Test', 1985, 'Acme', ['Acme'], 'Maze / Collect', 2, 'maze', 1, 4, 60.0, 1, 'joy4way', ''],
    'beta': ['Beta Test', 1991, 'Bolt', ['Bolt'], 'Shooter / Flying Vertical', 1, 'vshoot', 1, 8, 60.0, 2, 'joy8way', ''],
}


def names_in_menu(cabinet):
    tree = ElementTree.fromstring(cabinet.read('menu/list/gamelist.xml'))
    return {game.findtext('name') for game in tree.iter('game')}


class Menu(unittest.TestCase):

    def test_known_games_get_their_title(self):
        with Cabinet() as cabinet:
            cabinet.write('kit/known.json', json.dumps(GAMES))
            for name in GAMES:
                cabinet.add_game(name)
            cabinet.run('cab_sync.py')
            self.assertEqual(names_in_menu(cabinet), {'Alpha Test', 'Beta Test'})
            self.assertEqual(json.loads(cabinet.read('share/cab-meta.json')), GAMES)

    def test_without_internet_a_game_shows_its_file_name(self):
        with Cabinet() as cabinet:
            cabinet.add_game('gamma')
            cabinet.run('cab_sync.py')
            self.assertEqual(names_in_menu(cabinet), {'gamma'})

    def test_a_game_without_a_logo_gets_its_title_as_logo(self):
        with Cabinet() as cabinet:
            cabinet.add_game('gamma')
            cabinet.run('cab_sync.py')
            logos = re.findall('<marquee>([^<]*gamma[^<]*)</marquee>', cabinet.read('menu/list/gamelist.xml'))
            self.assertTrue(logos)
            with open(logos[0], 'rb') as file:
                self.assertTrue(file.read().startswith(b'\x89PNG'))

    def test_an_empty_cabinet_starts(self):
        with Cabinet() as cabinet:
            cabinet.run('cab_sync.py')
            self.assertEqual(names_in_menu(cabinet), set())


class Settings(unittest.TestCase):

    def ask(self, cabinet, *questions):
        lines = ''.join(json.dumps(question) + '\n' for question in questions)
        answers = cabinet.run('settings.py', '3', 'serve', input=lines).stdout
        return [json.loads(line) for line in answers.splitlines()]

    def test_a_choice_from_the_phone_page_stays_set(self):
        with Cabinet() as cabinet:
            pages = self.ask(cabinet, {'do': 'list'})[0]['pages']
            self.assertGreater(len(pages), 5)
            sound = next(page for page in pages if any(row['n'] == 'MOVE SOUND' for row in page['rows']))
            answer = self.ask(cabinet, {'do': 'set', 'page': sound['n'], 'row': 'MOVE SOUND', 'at': 0})
            self.assertTrue(answer)
            self.assertTrue(re.match(r'0 ', cabinet.read('share/cab-sounds.txt')))

    def test_nonsense_gets_an_answer(self):
        with Cabinet() as cabinet:
            self.assertEqual(len(self.ask(cabinet, {'do': 'set', 'page': 'NO', 'row': 'NO', 'at': 1}, {})), 2)


class Screen(unittest.TestCase):

    def test_a_message_is_drawn(self):
        with Cabinet() as cabinet:
            before = cabinet.screen()
            cabinet.run('show.py', '3', 'HELLO', 'yellow:PRESS {play}')
            self.assertNotEqual(cabinet.screen(), before)


if __name__ == '__main__':
    unittest.main()
