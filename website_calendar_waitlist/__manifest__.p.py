# -*- coding: utf-8 -*-
##############################################################################
#
#    Odoo SA, Open Source Management Solution, third party addon
#    Copyright (C) 2022- Vertel AB (<https://vertel.se>).
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program. If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################

{
    'name': 'Calendar: Website Calendar Waitlist',
    # #if VERSION == "20.0"
    'version': '20.0.1.0.0',
    # #elif VERSION == "19.0"
    'version': '19.0.1.0.0',
    # #else
    'version': '18.0.1.0.0',
    # #endif
    # Version ledger: 14.0 = Odoo version. 1 = Major. Non regressionable code. 2 = Minor. New features that are regressionable. 3 = Bug fixes
    'summary': 'Schedule bookings with clients.',
    'category': 'Calendar',
    'description': '''
Website Calendar Waitlist
=========================

    Schedule bookings with clients.

    Features:

        - Web integration: Exposes HTTP endpoints for external systems.
        - UI Integration: Extends 3 view(s) in the Odoo interface.
        - Extends Odoo: Builds on calendar.booking.type, calendar.booking.type.waitlist.
    ''',
    #'sequence': '1',
    'sequence': '131',
    'author': 'Vertel Sverige AB',
    'website': 'https://vertel.se/apps/odoo-calendar/website_calendar_waitlist',
    'images': ['static/description/banner.png'], # 560x280 px.
    'license': 'AGPL-3',
    'contributor': '',
    'maintainer': 'Vertel AB',
    'repository': 'https://github.com/vertelab/odoo-calendar',
    'depends': ['website_calendar_ce', 'website_calendar_event', 'hr', 'base'],
    'data': [
        'views/calendar_booking_views.xml',
        'views/website_waitlist_templates.xml',
        'views/project_portal_templates.xml',
        # #if VERSION >= "20.0"
        'security/ir.access.csv',
        # #else
        'security/ir.model.access.csv',
        # #endif
    ],
    'demo': [
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
