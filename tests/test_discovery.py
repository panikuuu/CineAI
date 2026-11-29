import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from cineai.discovery import browse_weights
from cineai.evening_query import parse_query
from cineai.main import application
from cineai.models import DiscoverySignal, Movie, RecentView, db
from cineai.routes import Service


class DiscoveryTests(unittest.TestCase):
    def test_one_view_does_not_set_taste_two_related_titles_do_and_interest_decays(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory)
            with application(storage).app_context():
                db.create_all()
                db.session.add_all([Movie(id=1, title="Первый фильм", genres="Детектив"),
                                    Movie(id=2, title="Второй фильм", genres="Детектив")])
                db.session.commit()
                service = Service(storage)
                service.register("Зритель", "мой пароль")
                viewer = service.user.id
                service.record_view(1)
                service.record_view(1)
                self.assertEqual(browse_weights(viewer), {})
                service.record_view(2)
                self.assertEqual(set(browse_weights(viewer)), {1, 2})
                for row in RecentView.query.all():
                    row.opened = datetime.utcnow() - timedelta(days=4)
                db.session.commit()
                self.assertEqual(browse_weights(viewer), {})
                service.record_interest("search", "нераспознанный исходный запрос")
                self.assertEqual(DiscoverySignal.query.count(), 0)
                db.session.remove()
                db.engine.dispose()

    def test_evening_query_keeps_quoted_constraints(self):
        self.assertEqual(parse_query("Детектив без жести на полтора часа"), ({"детектив"}, set(), 90, True, False))
        self.assertEqual(parse_query("Комедия без ужасов на 1 час 40 минут"), ({"комедия"}, {"ужасы"}, 100, False, False))
