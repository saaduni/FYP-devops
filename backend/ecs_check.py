import boto3
ecs=boto3.client('ecs','us-east-1')
logs=boto3.client('logs','us-east-1')
clusters=ecs.list_clusters()['clusterArns']
for c in clusters:
 svcs=ecs.list_services(cluster=c,launchType='FARGATE')['serviceArns']
 for s in svcs:
  if '38d23911' in s:
   print('Service:',s)
   desc=ecs.describe_services(cluster=c,services=[s])['services'][0]
   print('Status:',desc['status'])
   print('Running:',desc['runningCount'])
   print('Desired:',desc['desiredCount'])
   tasks=ecs.list_tasks(cluster=c,serviceName=s,desiredStatus='RUNNING')['taskArns']
   print('Tasks:',len(tasks))
   if tasks:
    t=ecs.describe_tasks(cluster=c,tasks=tasks)['tasks'][0]
    print('Task status:',t['lastStatus'])
    print('Health:',t.get('healthStatus','N/A'))
