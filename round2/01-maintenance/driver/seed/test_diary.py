import unittest
from diary import project


def e(key, kind, person="ivy", chapter="winter", day=3):
    return dict(id=key, kind=kind, person=person, chapter=chapter, day=day)


class Diary(unittest.TestCase):
    def test_delivery_retry(self):
        entry = e("bell", "new_classmate")
        self.assertEqual(project([entry], [entry]), [entry])

    def test_someone_elses_absence(self):
        other = e("absent", "stayed_home", person="finn")
        self.assertEqual(project([other], [e("school", "back_to_school", day=4)]), [other])
