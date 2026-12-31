#!/usr/bin/env node
import * as cdk from 'aws-cdk-lib';
import { FastFoodShopStack } from '../lib/fastfood-shop-stack';

const app = new cdk.App();

// Pass the secret at deploy time (-c adminToken=...) or set ADMIN_TOKEN. Never commit it.
new FastFoodShopStack(app, 'fastfood-shop-stack', {
  adminToken: app.node.tryGetContext('adminToken') ?? process.env.ADMIN_TOKEN ?? '',
  deliveryFee: Number(app.node.tryGetContext('deliveryFee') ?? 150),
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION ?? 'us-east-1',
  },
});
