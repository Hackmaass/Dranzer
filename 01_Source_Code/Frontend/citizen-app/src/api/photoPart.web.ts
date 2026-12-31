export async function photoPart(uri: string, _name: string, _type: string): Promise<Blob> {
  return (await fetch(uri)).blob();
}
