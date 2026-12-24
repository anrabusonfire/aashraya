import pytest
from django.core.management import call_command
from rest_framework.test import APIClient
from core.models import User,Profile

@pytest.fixture(scope='session')
def django_db_setup(django_db_setup,django_db_blocker):
    with django_db_blocker.unblock():
        call_command('seed_taxonomy',verbosity=0)
        call_command('import_geography',pilot=True,verbosity=0)
        call_command('seed_demo',verbosity=0)

@pytest.fixture
def citizen(db):
    user=User.objects.create_user('citizen@example.invalid','Strong-Password-409!',full_name='Test Citizen')
    Profile.objects.create(user=user)
    return user

@pytest.fixture
def client(citizen):
    client=APIClient();client.force_authenticate(citizen);return client
