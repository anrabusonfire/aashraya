import re
import nepali_datetime
from rest_framework import serializers


class BikramSambatBirthDate(serializers.Field):
    """Accept BS at the boundary; keep Gregorian dates for existing age calculations."""
    def to_internal_value(self, value):
        if not isinstance(value, str):
            raise serializers.ValidationError('Enter a BS date as YYYY-MM-DD.')
        value = value.strip().translate(str.maketrans('०१२३४५६७८९', '0123456789')).replace('/', '-')
        if not re.fullmatch(r'\d{4}-\d{1,2}-\d{1,2}', value):
            raise serializers.ValidationError('Enter a BS date as YYYY-MM-DD.')
        try:
            year, month, day = map(int, value.split('-'))
            return nepali_datetime.date(year, month, day).to_datetime_date()
        except (ValueError, OverflowError):
            raise serializers.ValidationError('Invalid or unsupported BS date. Check the year, month and day.')

    def to_representation(self, value):
        if not value:
            return None
        try:
            bs = nepali_datetime.date.from_datetime_date(value)
            return f'{bs.year:04d}-{bs.month:02d}-{bs.day:02d}'
        except (ValueError, OverflowError):
            # Older stored AD records remain intact; ask the citizen to correct the date.
            return None
