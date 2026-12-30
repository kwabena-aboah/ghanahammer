import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('gh_accounts', '0006_platformintegrationsettings_auction_featured_listing_price_ghs_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='platformintegrationsettings',
            name='winner_pickup_deadline_days',
            field=models.PositiveSmallIntegerField(
                default=7,
                validators=[
                    django.core.validators.MinValueValidator(1),
                    django.core.validators.MaxValueValidator(365),
                ],
            ),
        ),
    ]