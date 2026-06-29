#############################################################
# Pre-Token-Generation Lambda (V2_0)                        #
# Inyecta los custom claims (org_id/project_ids/roles_json) #
# que el OIDCAuthAdapter exige, leyéndolos de los custom    #
# attributes del usuario en Cognito. NO toca DB (sin VPC).  #
#############################################################

# Empaqueta el handler. Puro stdlib (un solo .py, sin deps) → sin layers, sin pip.
data "archive_file" "pretoken" {
  type        = "zip"
  source_file = "${path.module}/lambda/pretoken.py"
  output_path = "${path.module}/lambda/pretoken.zip"
}

data "aws_iam_policy_document" "pretoken_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "pretoken" {
  name               = "${var.name_prefix}-cognito-pretoken"
  assume_role_policy = data.aws_iam_policy_document.pretoken_assume.json
  tags               = var.tags
}

# Solo CloudWatch Logs: la Lambda NO lee DB/secretos, solo transforma atributos.
resource "aws_iam_role_policy_attachment" "pretoken_logs" {
  role       = aws_iam_role.pretoken.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_lambda_function" "pretoken" {
  function_name = "${var.name_prefix}-cognito-pretoken"
  role          = aws_iam_role.pretoken.arn
  runtime       = "python3.12"
  handler       = "pretoken.handler"
  architectures = ["arm64"] # más barato; el código es puro stdlib

  filename         = data.archive_file.pretoken.output_path
  source_code_hash = data.archive_file.pretoken.output_base64sha256

  timeout     = 5
  memory_size = 128

  tags = var.tags
}

# Permite que ESTE user pool invoque la Lambda (source_arn la restringe a este pool).
# Patrón estándar AWS: el pool referencia la Lambda (lambda_config) y el permission referencia
# el pool. Grafo acíclico (lambda → pool → permission). Cognito valida el permiso en RUNTIME
# (al disparar el trigger durante el login), NO al asociar el trigger, así que un solo apply
# basta. Si por algún motivo el apply fallara al asociar el trigger por permiso, re-aplicá: el
# permission ya estará creado.
resource "aws_lambda_permission" "pretoken_cognito" {
  statement_id  = "AllowCognitoInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.pretoken.function_name
  principal     = "cognito-idp.amazonaws.com"
  source_arn    = aws_cognito_user_pool.this.arn
}
