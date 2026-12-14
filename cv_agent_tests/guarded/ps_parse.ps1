# Parse only. Never call, dot-source or expand input as a command.
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
while ($null -ne ($line = [Console]::ReadLine())) {
    try {
        $text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($line))
        $problems = $null
        $tokens = $null
        $tree = [Management.Automation.Language.Parser]::ParseInput($text,[ref]$tokens,[ref]$problems)
        if ($problems.Count -or $tokens.Count -gt 800) {throw 'invalid or large input'}
        $all = $tree.FindAll({$true},$true)
        $ids = @{}
        $items = for ($index=0; $index -lt $all.Count; $index++) {
            $node = $all[$index]
            $ids.Add($node,$index)
            $kind = $node.GetType().Name -replace 'Ast$',''
            $parentId = if ($null -eq $node.Parent) {-1} else {$ids[$node.Parent]}
            $record = @{k=$kind;p=$parentId;t=$node.Extent.Text}
            switch ($kind) {
                'Command' {
                    if ($node.InvocationOperator.ToString() -ne 'Unknown') {throw 'invocation'}
                    if ($node.Redirections.Count -and ($node.GetCommandName() -ne 'rg' -or
                        $node.Redirections.Count -ne 1 -or $node.Redirections[0].Extent.Text -cne '2>$null')) {throw 'redirection'}
                    $record.v=$node.GetCommandName()
                }
                'CommandParameter' {
                    if ($null -ne $node.Argument) {throw 'named argument'}
                    $record.v=$node.ParameterName
                }
                'Pipeline' { if ($node.Background) {throw 'background'} }
                'StringConstantExpression' { $record.v=$node.Value }
                'ExpandableStringExpression' { $record.v=$node.Value }
                'VariableExpression' { if ($node.Splatted) {throw 'splat'}; $record.v=$node.VariablePath.UserPath }
                'AssignmentStatement' { $record.v=$node.Operator.ToString() }
                'BinaryExpression' { $record.v=$node.Operator.ToString() }
                'UnaryExpression' { $record.v=$node.TokenKind.ToString() }
                'NamedBlock' { if (-not $node.Unnamed) {throw 'named block'} }
                'ForEachStatement' { if ($node.Flags.ToString() -ne 'None') {throw 'loop'} }
            }
            $record
        }
        [Console]::WriteLine((ConvertTo-Json -InputObject @($items) -Depth 4 -Compress))
    } catch {
        [Console]::WriteLine('[]')
    }
}
