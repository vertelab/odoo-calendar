# -*- coding: utf-8 -*-
##############################################################################
#
#    Odoo SA, Open Source Management Solution, third party addon
#    Copyright (C) 2022- Vertel Sverige AB (<https://vertel.se>).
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
    'name': 'Calendar: Public Holiday Nager Date',
    'version': '18.0.1.1.0',
    # Version ledger: 14.0 = Odoo version. 1 = Major. Non regressionable code. 2 = Minor. New features that are regressionable. 3 = Bug fixes
    'summary': 'Get Public Holidays from Nager.Date .',
    'category': 'Calendar',
    'description': '''
Public Holiday Nager Date
=========================

    Sets up a REST API that enables Odoo to sync calendar events from Nager.Date

    https://date.nager.at/api/v3/PublicHolidays/{ar}/{country code}

    Features:

        - UI Integration: Extends 1 view(s) in the Odoo interface.
        - Extends Odoo: Builds on calendar.public.holiday.
    ''',
    #'sequence': '1',
    'author': 'Vertel Sverige AB',
    'website': 'https://vertel.se/apps/odoo-calendar/calendar_public_holiday_nager',
    'images': ['static/description/banner.png'], # 560x280 px.
    'license': 'AGPL-3',
    'contributor': '',
    'maintainer': 'Vertel Sverige AB',
    'depends': ['calendar_public_holiday', 'cron_tick'],
    'external_dependencies': {
        'python': ['requests'],
    },
    'data': [
        'views/calendar_public_holiday_view.xml',
        'data/cron_tasks.xml',
    ],
    'application': False,
    'installable': True,
}
