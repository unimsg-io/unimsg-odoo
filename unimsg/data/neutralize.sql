UPDATE unimsg_account
   SET token = 'dummy_token',
       app_secret = 'dummy_secret',
       app_secret_previous = NULL,
       webhook_state = 'unknown';
