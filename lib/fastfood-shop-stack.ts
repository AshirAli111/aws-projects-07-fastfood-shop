import * as cdk from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as path from 'path';

export interface FastFoodShopStackProps extends cdk.StackProps {
  /** Secret required (header x-admin-token) for staff actions. */
  adminToken: string;
  /** Flat delivery charge in rupees. Pickup is free. */
  deliveryFee?: number;
}

export class FastFoodShopStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props: FastFoodShopStackProps) {
    super(scope, id, props);

    if (!props.adminToken || props.adminToken.length < 12) {
      throw new Error('adminToken is required (min 12 chars). Deploy with: -c adminToken=<your-secret>');
    }
    const deliveryFee = props.deliveryFee ?? 150;
    if (!Number.isInteger(deliveryFee) || deliveryFee < 0) {
      throw new Error('deliveryFee must be a whole number, 0 or more');
    }

    // Tables are retained on stack deletion to protect the data.
    const makeTable = (id: string, name: string, key: string) =>
      new dynamodb.Table(this, id, {
        tableName: name,
        partitionKey: { name: key, type: dynamodb.AttributeType.STRING },
        billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
        removalPolicy: cdk.RemovalPolicy.RETAIN,
      });
    const menu = makeTable('MenuTable', 'fastfood-shop-menu', 'id');
    const orders = makeTable('OrdersTable', 'fastfood-shop-orders', 'code');

    const fn = new lambda.Function(this, 'AppLambda', {
      functionName: 'fastfood-shop-lambda',
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'fastfood.lambda_handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', 'lambdas'), { exclude: ['__pycache__'] }),
      timeout: cdk.Duration.seconds(20),
      memorySize: 256,
      logGroup: new logs.LogGroup(this, 'AppLogGroup', {
        retention: logs.RetentionDays.ONE_MONTH,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      }),
      environment: {
        ADMIN_TOKEN: props.adminToken,
        DELIVERY_FEE: String(deliveryFee),
        MENU_TABLE_NAME: menu.tableName,
        ORDERS_TABLE_NAME: orders.tableName,
      },
    });
    menu.grantReadWriteData(fn);
    orders.grantReadWriteData(fn);

    const fnUrl = fn.addFunctionUrl({ authType: lambda.FunctionUrlAuthType.NONE });
    new cdk.CfnOutput(this, 'AppUrl', { value: fnUrl.url });
  }
}
