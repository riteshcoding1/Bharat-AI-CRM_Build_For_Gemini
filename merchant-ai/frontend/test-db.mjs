import EmbeddedPostgres from 'embedded-postgres';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {randomBytes} from 'node:crypto';
import {createServer} from 'node:net';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const demo=process.argv.includes('--demo');
const demoPort=process.env.MERCHANT_DEMO_PORT??'8080';
if(demo&&(!/^\d{1,5}$/.test(demoPort)||Number(demoPort)<1024||Number(demoPort)>65535))throw new Error('Invalid MERCHANT_DEMO_PORT');
const root=fileURLToPath(new URL('..',import.meta.url));
const dir=await mkdtemp(join(tmpdir(),'merchant-test-'));
const server=createServer();await new Promise((ok,fail)=>server.once('error',fail).listen(0,'127.0.0.1',ok));
const port=server.address().port;await new Promise(ok=>server.close(ok));
const password=randomBytes(24).toString('hex');
const pg=new EmbeddedPostgres({databaseDir:join(dir,'db'),user:'merchant_test',password,port,persistent:true,
 postgresFlags:['-h','127.0.0.1','-k',dir],onLog:()=>{},onError:console.error});
let started=false;
try{
 await pg.initialise();await pg.start();started=true;
 await pg.createDatabase('merchant_test');
 const dsn='postgresql://merchant_test:'+password+'@127.0.0.1:'+port+'/merchant_test';
 const args=demo?['-m','uvicorn','app:app','--host','127.0.0.1','--port',demoPort,'--ws-max-size','65536']:
    ['-m','unittest','discover','-s','tests','-v'];
 const p=spawn(join(root,'.venv/bin/python'),args,{
    cwd:root,env:{...process.env,MERCHANT_DEMO_STOCK:'1',MERCHANT_TEST_DATABASE_URL:demo?'':dsn,MERCHANT_DATABASE_URL:demo?dsn:''},stdio:'inherit'});
 const stop=()=>p.kill('SIGTERM');
 process.on('SIGINT',stop);process.on('SIGTERM',stop);
 try{process.exitCode=await new Promise((ok,fail)=>{p.once('error',fail);p.once('exit',code=>ok(code??(demo?0:1)));});}
 finally{process.off('SIGINT',stop);process.off('SIGTERM',stop);}
}finally{
 if(started)await pg.stop();
 await rm(dir,{force:true,recursive:true});
}
