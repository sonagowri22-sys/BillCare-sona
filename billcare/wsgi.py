import os
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "billcare.settings")
call_command("collectstatic", interactive=False, verbosity=0)
application = get_wsgi_application()
