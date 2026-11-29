import time

from django.core.management.base import BaseCommand, CommandError

from reservas.services import liberar_reservas_vencidas


class Command(BaseCommand):
    help = "Libera periódicamente las reservas de stock vencidas."

    def add_arguments(self, parser):
        parser.add_argument(
            "--intervalo",
            type=int,
            default=30,
            help="Segundos entre cada búsqueda de reservas vencidas.",
        )

    def handle(self, *args, **options):
        intervalo = options["intervalo"]
        if intervalo < 1:
            raise CommandError("--intervalo debe ser al menos 1 segundo.")

        self.stdout.write(
            self.style.SUCCESS(
                f"Buscando reservas vencidas cada {intervalo} segundos. "
                "Detén el proceso con Ctrl+C."
            )
        )
        while True:
            liberadas = liberar_reservas_vencidas()
            if liberadas:
                self.stdout.write(f"Reservas liberadas: {liberadas}")
            time.sleep(intervalo)
