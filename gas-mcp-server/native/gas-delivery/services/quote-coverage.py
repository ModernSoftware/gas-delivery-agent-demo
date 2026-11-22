"""Private geometry helper: no database credentials or model-provided coverage."""
import json
import sys
from shapely.geometry import Point, shape


def covering_zone(address, zones):
    point = Point(address['longitude'], address['latitude'])
    for zone in sorted(zones, key=lambda item: item['id']):
        polygon = shape(zone['geometry'])
        if polygon.geom_type != 'Polygon' or not polygon.is_valid or polygon.is_empty:
            raise ValueError('Invalid delivery geometry')
        # Same policy as check_serviceability: covers includes polygon boundaries.
        if polygon.covers(point):
            return zone['id']
    return None


if __name__ == '__main__':
    data = json.load(sys.stdin)
    print(json.dumps(covering_zone(data['address'], data['zones'])))
