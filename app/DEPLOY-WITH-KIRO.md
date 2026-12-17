# 用 Kiro 照教程部署 Jam Ubat

教程：https://docs.eliteacademy.id/tutorials/partyrock-to-aws-kiro/tutorial.html

> ⚠️ **不要用 Prompt 1（Build）**。我们的 app 已经写好了，Prompt 1 会重写 frontend/ 和 backend/，把现有的程式盖掉。

## 步骤

1. Kiro 右上角打开聊天面板，确认模式是 **Supervised**（不是 Autopilot）。
2. 教程 **Step 0**：按 Prompt 0 旁边的 📋 Copy，贴到 Kiro 聊天框送出。它会装 AWS CLI、SAM CLI、Git、GitHub CLI，每个指令看过再按 Approve。要 Mac 密码时，你自己在 Kiro 的终端机里输入。
   - Kiro 说要重开时：关掉 Kiro 再打开，然后输入 "Check the tools again."
3. **跳过 Step 3（Prompt 1）。**
4. 教程 **Step 4**：按 Prompt 2 旁边的 📋 Copy，贴到聊天框，**在后面再加上下面这段**，然后送出：

```
Notes for this project:
- The app is already built. Do not run the build prompt and do not rewrite backend/ or frontend/.
- Stack name: jam-ubat-bedrock-app.
- For the API test in step 5, POST to /plan with this body and the x-api-key header:
  {"labels":[{"drug_name":"TEST","strength":"1mg","dose_amount":1,"times_per_day":1}],"language":"en","today":"2026-12-04"}
  Expect HTTP 200 with a JSON "plan".
- Only change code if a deploy error needs it, and tell me what and why before changing it.
```

5. Kiro 问 Account ID 时，填你们队 sandbox（ETA-Sandbox-90）的 12 位数字，在 AWS access portal 可以看到。
6. 浏览器跳出来时，确认代码一样，按 **Allow**。
7. 最后 Kiro 会给一个表格，里面有 **FrontendUrl**（https://xxxx.cloudfront.net）。把它告诉 Claude，Claude 会用 Demo Mode 测试，再跑 20 张标签的准确率。

## 注意

- 额度 USD 20 全队共用，到 USD 16 会冻结。部署本身很便宜，主要花费是 Bedrock 的用量。
- 不要按 sandbox 租约上的 **Terminate**。
- 不要把任何金钥或密码贴进聊天框。
