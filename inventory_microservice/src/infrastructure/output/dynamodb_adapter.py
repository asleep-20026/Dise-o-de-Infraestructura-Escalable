import boto3
import os
from typing import List, Optional
from dotenv import load_dotenv

from src.domain.models import Product
from src.domain.ports.inventory_repository import InventoryRepository

load_dotenv()

class DynamoDBAdapter(InventoryRepository):
    def __init__(self):
        boto_args = {
            'region_name': os.getenv('AWS_DEFAULT_REGION', 'us-east-1'),
            'aws_access_key_id': os.getenv('AWS_ACCESS_KEY_ID'),
            'aws_secret_access_key': os.getenv('AWS_SECRET_ACCESS_KEY')
        }
        
        if os.getenv('ENVIRONMENT', '').lower() == 'local':
            boto_args['endpoint_url'] = os.getenv('DYNAMODB_LOCAL_ENDPOINT', 'http://localhost:8000')

        self.dynamodb = boto3.resource('dynamodb', **boto_args)
        self.products_table = self.dynamodb.Table(os.getenv('DYNAMODB_TABLE_PRODUCTS', 'TazasProducts'))

    def get_all_products(self) -> List[Product]:
        try:
            response = self.products_table.scan()
            items = response.get('Items', [])
            products = []
            for item in items:
                products.append(
                    Product(
                        id=item.get('id', ''),
                        name=item.get('name', ''),
                        price=float(item.get('price', 0.0)),
                        description=item.get('description'),
                        colors=item.get('colors'),
                        capacity_oz=int(item.get('capacity_oz')) if item.get('capacity_oz') else None,
                        image_url=item.get('image_url')
                    )
                )
            return products
        except Exception as e:
            print(f"Error fetching products from DynamoDB: {e}")
            return []

    def get_product_by_id(self, product_id: str) -> Optional[Product]:
        try:
            response = self.products_table.get_item(Key={'id': product_id})
            item = response.get('Item')
            if item:
                return Product(
                    id=item.get('id', ''),
                    name=item.get('name', ''),
                    price=float(item.get('price', 0.0)),
                    description=item.get('description'),
                    colors=item.get('colors'),
                    capacity_oz=int(item.get('capacity_oz')) if item.get('capacity_oz') else None,
                    image_url=item.get('image_url')
                )
            return None
        except Exception as e:
            print(f"Error fetching product {product_id}: {e}")
            return None
