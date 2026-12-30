from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('gh_auctions', '0003_historical_winner_contact_details'),
    ]

    operations = [
        migrations.AddField(
            model_name='auction',
            name='winner_pickup_confirmed_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='historicalauction',
            name='winner_pickup_confirmed_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]