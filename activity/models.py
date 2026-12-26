from django.db import models


class ActivitySetting(models.Model):
    title = models.CharField(max_length=300)
    booking_open = models.BooleanField('Buchung freigeschaltet', default=False)

    @classmethod
    def get(cls):
        """Die eine Einstellungszeile. Fehlt sie noch, eine ungespeicherte mit Standardwerten."""
        return cls.objects.order_by('pk').first() or cls(title='Tag der offenen Tür')


class ActivityBlock(models.Model):
    name = models.CharField(max_length=200)
    order = models.PositiveIntegerField(default=0, help_text="Order of this block")

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['order', 'id']


class Activity(models.Model):
    """Angebotskombination: zwei Angebote, die ein Kind nacheinander besucht."""
    offer_1 = models.CharField('Angebot 1', max_length=200)
    # leer nur bei übernommenen Einträgen, die sich nicht eindeutig auftrennen ließen
    offer_2 = models.CharField('Angebot 2', max_length=200, blank=True)
    order = models.PositiveIntegerField(default=0, help_text="Order of this activity")

    def __str__(self):
        return ' & '.join(offer for offer in (self.offer_1, self.offer_2) if offer)

    class Meta:
        verbose_name_plural = 'Activities'
        ordering = ['order', 'offer_1']


class BookedActivity(models.Model):
    block = models.ForeignKey(ActivityBlock, on_delete=models.PROTECT)
    activity = models.ForeignKey(Activity, on_delete=models.PROTECT)
    student_name = models.CharField(max_length=200)
    parents_name = models.CharField(max_length=200)

    class Meta:
        verbose_name_plural = 'Booked Activities'
        ordering = ['student_name']
