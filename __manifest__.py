{
    'name': 'TransitOps',
    'version': '1.0',
    'category': 'Operations/Fleet',
    'summary': 'Smart transport operations platform for fleet, trips, maintenance, and expenses',
    'description': """
TransitOps - Smart Transport Operations Platform
=================================================
Manage vehicles, drivers, trip dispatching, maintenance, fuel logs,
expenses, and operational analytics with role-based access control.
""",
    'depends': ['base', 'mail'],
    'author': 'TransitOps Team',
    'data': [
        'security/transitops_security.xml',
        'security/ir.access.csv',
        'views/transitops_menus.xml',
    ],
    'application': True,
    'license': 'LGPL-3',
}
