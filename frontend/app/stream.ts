export type WebSource = {id:string; title:string; url:string; excerpt:string; retrieved_at:string};
export type ChatEvent = {conversation_id?:string; text?:string; error?:string; done?:boolean; truncated?:boolean; message_id?:string; elapsed_seconds?:number; sources?:WebSource[]};
export function parseFrames(buffer:string): {events:ChatEvent[]; remainder:string} {
 const events:ChatEvent[] = [];
 let index:number;
 while ((index=buffer.indexOf("\n\n"))>=0) {
  const frame=buffer.slice(0,index);
  buffer=buffer.slice(index+2);
  if (frame.startsWith("data: ")) events.push(JSON.parse(frame.slice(6)) as ChatEvent);
 }
 return {events,remainder:buffer};
}
