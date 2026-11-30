from django.db import models

DEFAULTS_CONTENIDO = {
    'inicio': {
        'heroTitulo': 'Componentes tecnológicos para tus proyectos',
        'heroTexto': 'Microcontroladores, sensores y hardware para estudiantes, desarrolladores y entusiastas. Compra rápido y seguro.',
        'bannerImagen': 'https://placehold.co/1200x400/0a58ca/ffffff?text=UAtech',
        'logo_url': 'https://i.postimg.cc/brrLQTrR/bbe4ce6e-6b6d-4a7e-ba0c-cca51828d847.webp',
        'ctaTexto': 'Ver catálogo',
        'ctaEnlace': '/catalogo',
        'promoTexto': 'Envíos a todo Chile · Soporte técnico incluido',
    },
    'quienes': {
        'titulo': 'Sobre UAtech',
        'intro': 'Somos un equipo de estudiantes de Ingeniería Civil Informática apasionados por el desarrollo de software, la robótica y los sistemas integrados.',
        'mision': 'Facilitar el acceso a componentes tecnológicos, microcontroladores y sensores de alta calidad para estudiantes, desarrolladores y entusiastas del hardware, entregando una experiencia de compra rápida y confiable.',
        'vision': 'Convertirnos en la plataforma de comercio electrónico líder a nivel nacional para insumos de IoT y automatización, destacando por nuestra excelencia técnica, código limpio y soporte excepcional.',
    },
    'contacto': {
        'intro': '¿Dudas sobre un componente o tu pedido? Escríbenos y te responderemos a la brevedad.',
        'direccion': 'Sede Providencia, Santiago',
        'correo': 'soporte@uatech.cl',
        'telefono': '+56 9 1234 5678',
    },
}


class ConfiguracionTema(models.Model):
    TEMA_DEFAULT = 'uatech-clasico'
    TEMAS = [
        ('uatech-clasico', 'UAtech Clásico'),
        ('circuito-nocturno', 'Circuito Nocturno'),
        ('carbono-carmesi', 'Carbono & Carmesí'),
        ('acero-cian', 'Acero & Cian'),
    ]

    tema = models.CharField(max_length=20, choices=TEMAS, default=TEMA_DEFAULT)
    updated = models.DateTimeField(auto_now=True, verbose_name='Fecha Actualización')

    class Meta:
        verbose_name = 'Configuración de Tema'
        verbose_name_plural = 'Configuración de Tema'

    def __str__(self):
        return f"Tema activo: {self.tema}"

    @classmethod
    def obtener_actual(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={'tema': cls.TEMA_DEFAULT})
        validos = {clave for clave, _ in cls.TEMAS}
        if obj.tema not in validos:
            obj.tema = cls.TEMA_DEFAULT
            obj.save(update_fields=['tema', 'updated'])
        return obj


class ContenidoSeccion(models.Model):
    SECCION_INICIO = 'inicio'
    SECCION_QUIENES = 'quienes'
    SECCION_CONTACTO = 'contacto'
    SECCIONES = [
        (SECCION_INICIO, 'Inicio'),
        (SECCION_QUIENES, 'Quiénes Somos'),
        (SECCION_CONTACTO, 'Contacto'),
    ]

    seccion = models.CharField(max_length=30, choices=SECCIONES, unique=True)
    datos = models.JSONField(default=dict)
    updated = models.DateTimeField(auto_now=True, verbose_name='Fecha Actualización')

    class Meta:
        verbose_name = 'Contenido de Sección'
        verbose_name_plural = 'Contenidos de Secciones'

    def __str__(self):
        return self.get_seccion_display()

    @classmethod
    def obtener_todo(cls):
        existentes = {c.seccion: c.datos for c in cls.objects.all()}
        return {
            clave: {**default, **existentes.get(clave, {})}
            for clave, default in DEFAULTS_CONTENIDO.items()
        }
