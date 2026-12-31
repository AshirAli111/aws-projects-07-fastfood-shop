import * as cdk from 'aws-cdk-lib';
import { Template } from 'aws-cdk-lib/assertions';
import { FastFoodShopStack } from '../lib/fastfood-shop-stack';

describe('FastFoodShopStack', () => {
  const template = Template.fromStack(new FastFoodShopStack(new cdk.App(), 'Test', { adminToken: 'test-token-123456' }));

  test('creates the Lambda, two tables and a public URL', () => {
    template.hasResourceProperties('AWS::Lambda::Function', { Runtime: 'python3.12', Handler: 'fastfood.lambda_handler' });
    template.resourceCountIs('AWS::DynamoDB::Table', 2);
    template.hasResourceProperties('AWS::Lambda::Url', { AuthType: 'NONE' });
  });

  test('rejects a short admin token', () => {
    expect(() => new FastFoodShopStack(new cdk.App(), 'A', { adminToken: 'short' })).toThrow(/adminToken/);
  });

  test('rejects a bad delivery fee', () => {
    expect(() => new FastFoodShopStack(new cdk.App(), 'B', { adminToken: 'test-token-123456', deliveryFee: -5 })).toThrow(/deliveryFee/);
  });
});
