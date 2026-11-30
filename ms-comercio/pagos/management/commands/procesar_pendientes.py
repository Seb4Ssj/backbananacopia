from django.core.management.base import BaseCommand

from pagos.servicios import reintentar_pendientes


class Command(BaseCommand):
    help = 'Reintenta consolidaciones de stock y correos de confirmacion que fallaron.'

    def handle(self, *args, **options):
        enviados = reintentar_pendientes()
        self.stdout.write(self.style.SUCCESS(f'Correos enviados: {enviados}'))
