import boto3

dynamodb = boto3.client('dynamodb', endpoint_url='http://localhost:8002', region_name='us-east-1', aws_access_key_id='test', aws_secret_access_key='test')

tables = ['TazasProducts', 'TazasFAQ', 'TazasContacts']
for table in tables:
    try:
        dynamodb.create_table(
            TableName=table,
            KeySchema=[{'AttributeName': 'id', 'KeyType': 'HASH'}],
            AttributeDefinitions=[{'AttributeName': 'id', 'AttributeType': 'S'}],
            BillingMode='PAY_PER_REQUEST'
        )
        print(f'Table {table} created.')
    except Exception as e:
        print(e)

# langgraph_checkpoint_aws table
try:
    dynamodb.create_table(
        TableName='TazasChatHistory',
        KeySchema=[
            {'AttributeName': 'thread_id', 'KeyType': 'HASH'},
            {'AttributeName': 'checkpoint_ns', 'KeyType': 'RANGE'}
        ],
        AttributeDefinitions=[
            {'AttributeName': 'thread_id', 'AttributeType': 'S'},
            {'AttributeName': 'checkpoint_ns', 'AttributeType': 'S'},
            {'AttributeName': 'checkpoint_id', 'AttributeType': 'S'}
        ],
        GlobalSecondaryIndexes=[
            {
                'IndexName': 'checkpoint_id_index',
                'KeySchema': [
                    {'AttributeName': 'checkpoint_id', 'KeyType': 'HASH'}
                ],
                'Projection': {'ProjectionType': 'ALL'}
            }
        ],
        BillingMode='PAY_PER_REQUEST'
    )
    print('Table TazasChatHistory created.')
except Exception as e:
    print(e)

