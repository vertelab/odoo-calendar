# -*- coding: utf-8 -*-
# Copyright 2026 Vertel Sverige AB (<https://vertel.se>)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
"""Holidays collection and read-only collections.

The contracts pinned here are the two specs of the change
``caldav-holidays-collection``:

* ``caldav-holiday-collection`` — the Holidays collection is listed in
  ``PROPFIND /caldav/`` Depth 1, its domain names the marker field a
  holiday module sets on ``calendar.event`` (``HOLIDAY_MARKER_FIELD``), and
  it is empty (not an error) when that field is not installed.
* ``caldav-readonly-collection`` — ``caldav.collection.readonly`` (default
  False) trims ``current-user-privilege-set`` to read and refuses PUT,
  DELETE and MOVE with 403.

The controller is exercised through a small stand-in ``request`` (the same
pattern used by dms_webdav's tests): Odoo 18's ``HttpCase.setUpClass``
reaches for ``server.httpd``, which the prefork server checkmodule starts
does not have, so a class built on it reports errors instead of results.
"""
import io
from datetime import datetime

from odoo.tests import common, tagged

from ..controllers import main as controller_module
from ..models.caldav_collection import HOLIDAY_MARKER_FIELD, holiday_domain


class _FakeHttpRequest:
    """The httprequest attributes the controller reads."""

    def __init__(self, method='PROPFIND', path='/caldav/', headers=None,
                 body=b''):
        self.method = method
        self.path = path
        self.headers = headers or {}
        self.environ = {'wsgi.input': io.BytesIO(body)}
        self._body = body

    @property
    def url_root(self):
        return 'https://example.test/'

    def get_data(self, cache=True):
        return self._body


class _FakeRequest:
    """A stand-in for odoo.http.request bound to a real env."""

    def __init__(self, env, httprequest):
        self.env = env
        self.httprequest = httprequest

    def make_response(self, data, headers=None, cookies=None, status=200):
        # A real ``odoo.http.Response``: the @http.route wrapper calls
        # ``Response.load(result)``, which rejects anything else.
        from odoo.http import Response
        return Response(data, status=status, headers=headers)


@tagged('post_install', '-at_install')
class TestHolidayCollection(common.TransactionCase):
    """The shipped Holidays collection and its inert domain."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env['res.users'].create({
            'name': 'Holiday Test User',
            'login': 'holiday.test@example.test',
            'email': 'holiday.test@example.test',
        })
        cls.collection = cls.env.ref('calendar_caldav.collection_holidays')

    def _dispatch(self, collection, method='PROPFIND', headers=None,
                  path='/caldav/holidays/', body=b''):
        """Run ``_collection_dispatch`` for ``collection`` on a fake request."""
        httprequest = _FakeHttpRequest(method=method, path=path,
                                       headers=headers, body=body)
        fake = _FakeRequest(self.env(user=self.user), httprequest)
        controller = controller_module.CalDAVController()
        from unittest.mock import patch
        with patch.object(controller_module, 'request', fake), \
                patch.object(controller_module, '_basic_auth',
                             return_value=None), \
                patch.object(controller_module.urls, 'request', fake):
            response = controller._collection_dispatch(
                collection.dav_type, collection.slug)
        return response

    # ── The collection definition ───────────────────────────────────────

    def test_the_holidays_collection_is_declared(self):
        """Holidays is a calendar collection named Holidays, read-only."""
        self.assertTrue(self.collection)
        self.assertEqual(self.collection.name, 'Holidays')
        self.assertEqual(self.collection.dav_type, 'calendar')
        self.assertEqual(self.collection.model_name, 'calendar.event')
        self.assertEqual(self.collection.sequence, 25)
        self.assertTrue(self.collection.readonly,
                        'the holidays calendar must be read-only')

    def test_the_xml_domain_uses_the_marker_constant(self):
        """The shipped domain names the constant's field, not a stray name.

        data files cannot read a Python constant, so the marker name lives
        in the XML too — this pins the two together.
        """
        self.assertEqual(self.collection._eval_domain(), holiday_domain())
        self.assertEqual(holiday_domain(),
                         [(HOLIDAY_MARKER_FIELD, '=', True)])

    # ── Listing in the home set ─────────────────────────────────────────

    def test_the_collection_is_listed_in_the_home_set(self):
        """PROPFIND /caldav/ Depth 1 must include the Holidays href."""
        from unittest.mock import patch
        httprequest = _FakeHttpRequest(
            method='PROPFIND', path='/caldav/', headers={'Depth': '1'})
        fake = _FakeRequest(self.env(user=self.user), httprequest)
        controller = controller_module.CalDAVController()
        with patch.object(controller_module, 'request', fake), \
                patch.object(controller_module, '_basic_auth',
                             return_value=None), \
                patch.object(controller_module.urls, 'request', fake):
            response = controller.caldav_home()
        self.assertEqual(response.status_code, 207)
        body = response.get_data(as_text=True)
        self.assertIn('/caldav/holidays/', body)
        self.assertIn('<d:displayname>Holidays</d:displayname>', body)

    # ── Inert when the marker field is not installed ────────────────────

    def test_a_missing_domain_field_is_reported(self):
        """A leaf naming a field the model lacks is reported, others not."""
        self.assertEqual(
            self.collection._missing_domain_fields(
                [('no_such_field', '=', True)]),
            {'no_such_field'})
        self.assertEqual(
            self.collection._missing_domain_fields(
                [('name', '=', 'x'), '|', ('allday', '=', True),
                 ('categ_ids.name', 'ilike', 'x')]),
            set())

    def test_search_records_is_empty_without_the_marker_field(self):
        """The holidays search answers empty, not ValueError, when inert."""
        if HOLIDAY_MARKER_FIELD in self.env['calendar.event']._fields:
            self.skipTest('the marker field is installed in this database')
        records = self.collection.with_user_context(
            self.user).search_records()
        self.assertFalse(records)
        self.assertEqual(len(records), 0)

    def test_propfind_on_the_inert_collection_is_207_with_no_items(self):
        """An inert collection answers a valid multistatus, not 500."""
        if HOLIDAY_MARKER_FIELD in self.env['calendar.event']._fields:
            self.skipTest('the marker field is installed in this database')
        response = self._dispatch(
            self.collection, method='PROPFIND', headers={'Depth': '1'})
        self.assertEqual(response.status_code, 207)
        # One response for the collection itself, none for records.
        self.assertEqual(
            response.get_data(as_text=True).count('<d:response>'), 1)

    def test_a_domain_with_a_missing_field_is_empty_for_any_collection(self):
        """The guard is general: any collection with an unknown leaf is empty."""
        collection = self.env['caldav.collection'].create({
            'name': 'Inert Test',
            'slug': 'inert-test',
            'dav_type': 'calendar',
            'model_id': self.env['ir.model']._get_id('calendar.event'),
            'domain': "[('is_certainly_not_a_field', '=', True)]",
        })
        records = collection.with_user_context(self.user).search_records()
        self.assertFalse(records)

    def test_a_collection_with_a_valid_domain_still_works(self):
        """The guard must not disturb a collection whose fields exist."""
        event = self.env['calendar.event'].create({
            'name': 'Holiday domain regression test',
            'start': datetime(2026, 12, 26, 10, 0),
            'stop': datetime(2026, 12, 26, 11, 0),
            'partner_ids': [(6, 0, [self.user.partner_id.id])],
        })
        calendar_collection = self.env.ref(
            'calendar_caldav.collection_calendar')
        records = calendar_collection.with_user_context(
            self.user).search_records()
        self.assertIn(event, records)

    # ── Selecting events by a boolean marker ────────────────────────────

    def test_a_collection_selects_only_the_marked_events(self):
        """A boolean marker domain returns marked events and nothing else.

        This is the holidays mechanism exercised with a field that exists
        in every database (``allday``); the marker itself is checked below
        when a holiday module is installed.
        """
        marked = self.env['calendar.event'].with_context(
            no_mail_to_attendees=True).create({
                'name': 'Marked holiday',
                'start': datetime(2026, 12, 24, 0, 0),
                'stop': datetime(2026, 12, 25, 0, 0),
                'allday': True,
                'partner_ids': [(6, 0, [self.user.partner_id.id])],
            })
        unmarked = self.env['calendar.event'].with_context(
            no_mail_to_attendees=True).create({
                'name': 'Unmarked day',
                'start': datetime(2026, 12, 27, 10, 0),
                'stop': datetime(2026, 12, 27, 11, 0),
                'allday': False,
                'partner_ids': [(6, 0, [self.user.partner_id.id])],
            })
        collection = self.env['caldav.collection'].create({
            'name': 'All-day test',
            'slug': 'allday-test',
            'dav_type': 'calendar',
            'model_id': self.env['ir.model']._get_id('calendar.event'),
            'domain': "[('allday', '=', True)]",
        })
        records = collection.with_user_context(self.user).search_records()
        self.assertIn(marked, records)
        self.assertNotIn(unmarked, records)

    def test_a_marked_holiday_is_the_only_one_returned(self):
        """The real marker selects exactly the flagged event.

        Skipped when no holiday module is installed: the field is the
        contract of *that* module, not of calendar_caldav.
        """
        if HOLIDAY_MARKER_FIELD not in self.env['calendar.event']._fields:
            self.skipTest('no holiday module is installed')
        holiday = self.env['calendar.event'].with_context(
            no_mail_to_attendees=True).create({
                'name': 'Midsummer Eve',
                'start': datetime(2026, 6, 19, 0, 0),
                'stop': datetime(2026, 6, 20, 0, 0),
                'allday': True,
                HOLIDAY_MARKER_FIELD: True,
            })
        other = self.env['calendar.event'].with_context(
            no_mail_to_attendees=True).create({
                'name': 'Ordinary day',
                'start': datetime(2026, 6, 21, 0, 0),
                'stop': datetime(2026, 6, 22, 0, 0),
                'allday': True,
            })
        records = self.collection.with_user_context(
            self.user).search_records()
        self.assertIn(holiday, records)
        self.assertNotIn(other, records)


@tagged('post_install', '-at_install')
class TestReadonlyCollection(common.TransactionCase):
    """``readonly`` on a collection: privileges and refused writes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env['res.users'].create({
            'name': 'Readonly Test User',
            'login': 'readonly.test@example.test',
            'email': 'readonly.test@example.test',
        })
        cls.Event = cls.env['calendar.event']
        cls.model_id = cls.env['ir.model']._get_id('calendar.event')
        cls.readonly_collection = cls.env['caldav.collection'].create({
            'name': 'Read Only Calendar',
            'slug': 'readonly-calendar',
            'dav_type': 'calendar',
            'model_id': cls.model_id,
            'domain': "[('partner_ids', 'in', user.partner_id.id)]",
            'readonly': True,
        })
        cls.writable_collection = cls.env['caldav.collection'].create({
            'name': 'Writable Calendar',
            'slug': 'writable-calendar',
            'dav_type': 'calendar',
            'model_id': cls.model_id,
            'domain': "[('partner_ids', 'in', user.partner_id.id)]",
        })

    def _dav_record(self, collection, filename, method='PUT', body=b''):
        """Run ``dav_record`` for one record URL of ``collection``."""
        from unittest.mock import patch
        path = '/caldav/%s/%s' % (collection.slug, filename)
        httprequest = _FakeHttpRequest(
            method=method, path=path, headers={'Depth': '0'}, body=body)
        fake = _FakeRequest(self.env(user=self.user), httprequest)
        controller = controller_module.CalDAVController()
        with patch.object(controller_module, 'request', fake), \
                patch.object(controller_module, '_basic_auth',
                             return_value=None), \
                patch.object(controller_module.urls, 'request', fake):
            return controller.dav_record(collection.slug, filename)

    def _event(self, name='Readonly calendar event'):
        return self.Event.with_context(
            no_mail_to_attendees=True).create({
                'name': name,
                'start': datetime(2026, 11, 20, 10, 0),
                'stop': datetime(2026, 11, 20, 11, 0),
                'partner_ids': [(6, 0, [self.user.partner_id.id])],
            })

    def _props(self, collection):
        from unittest.mock import patch
        from ..controllers.main import _collection_props
        from ..services import urls
        with patch.object(urls, 'base_url', return_value='https://example.test'), \
                patch.object(urls, 'user_for_request', return_value=self.user):
            return _collection_props(collection, self.user)

    # ── The field ───────────────────────────────────────────────────────

    def test_readonly_defaults_to_false(self):
        """An existing collection is writable unless marked."""
        self.assertFalse(self.writable_collection.readonly)
        self.assertFalse(
            self.env.ref('calendar_caldav.collection_calendar').readonly)

    def test_readonly_can_be_set_from_data(self):
        """The data-XML sets the column (the Holidays row)."""
        self.assertTrue(
            self.env.ref('calendar_caldav.collection_holidays').readonly)

    # ── Privileges ──────────────────────────────────────────────────────

    def test_readonly_collection_announces_read_only(self):
        props = self._props(self.readonly_collection)
        self.assertIn('<d:privilege><d:read/></d:privilege>', props)
        for privilege in ('write', 'write-content', 'write-properties',
                          'bind', 'unbind'):
            self.assertNotIn('<d:privilege><d:%s/></d:privilege>' % privilege,
                             props,
                             'a read-only collection must not announce %s'
                             % privilege)

    def test_writable_collection_keeps_all_six_privileges(self):
        props = self._props(self.writable_collection)
        for privilege in ('read', 'write', 'write-content',
                          'write-properties', 'bind', 'unbind'):
            self.assertIn('<d:privilege><d:%s/></d:privilege>' % privilege,
                          props)

    # ── Refusals ────────────────────────────────────────────────────────

    def test_put_to_a_readonly_collection_is_refused(self):
        body = (
            b'BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n'
            b'UID:readonly-put-1\r\nSUMMARY:Should not exist\r\n'
            b'DTSTART:20261121T100000Z\r\nDTEND:20261121T110000Z\r\n'
            b'END:VEVENT\r\nEND:VCALENDAR\r\n')
        before = self.Event.search_count([('name', '=', 'Should not exist')])
        response = self._dav_record(
            self.readonly_collection, 'readonly-put-1.ics', method='PUT',
            body=body)
        self.assertEqual(response.status_code, 403)
        self.assertIn('<d:error', response.get_data(as_text=True))
        self.assertEqual(
            self.Event.search_count([('name', '=', 'Should not exist')]),
            before, 'a refused PUT must not create a record')

    def test_delete_in_a_readonly_collection_is_refused(self):
        event = self._event('Readonly delete target')
        response = self._dav_record(
            self.readonly_collection, '%s.ics' % event.uuid, method='DELETE')
        self.assertEqual(response.status_code, 403)
        self.assertIn('<d:error', response.get_data(as_text=True))
        self.assertTrue(event.exists(),
                        'a refused DELETE must leave the record in place')

    def test_move_in_a_readonly_collection_is_refused(self):
        event = self._event('Readonly move target')
        response = self._dav_record(
            self.readonly_collection, '%s.ics' % event.uuid, method='MOVE')
        self.assertEqual(response.status_code, 403)
        self.assertIn('<d:error', response.get_data(as_text=True))

    def test_copy_in_a_readonly_collection_is_refused(self):
        event = self._event('Readonly copy target')
        response = self._dav_record(
            self.readonly_collection, '%s.ics' % event.uuid, method='COPY')
        self.assertEqual(response.status_code, 403)

    def test_put_to_the_holidays_collection_is_refused(self):
        """The shipped Holidays calendar refuses writes for real."""
        holidays = self.env.ref('calendar_caldav.collection_holidays')
        body = (
            b'BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n'
            b'UID:holiday-put-1\r\nSUMMARY:Not a holiday\r\n'
            b'DTSTART:20261224T000000Z\r\nDTEND:20261225T000000Z\r\n'
            b'END:VEVENT\r\nEND:VCALENDAR\r\n')
        response = self._dav_record(
            holidays, 'holiday-put-1.ics', method='PUT', body=body)
        self.assertEqual(response.status_code, 403)
        self.assertIn('<d:error', response.get_data(as_text=True))

    # ── Writable collections still write ────────────────────────────────

    def test_put_to_a_writable_collection_still_creates(self):
        """Read-only is opt-in: a writable collection PUTs as before."""
        body = (
            b'BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n'
            b'UID:writable-put-1\r\nSUMMARY:Writable put target\r\n'
            b'DTSTART:20261122T100000Z\r\nDTEND:20261122T110000Z\r\n'
            b'END:VEVENT\r\nEND:VCALENDAR\r\n')
        response = self._dav_record(
            self.writable_collection, 'writable-put-1.ics', method='PUT',
            body=body)
        self.assertIn(response.status_code, (201, 204))
